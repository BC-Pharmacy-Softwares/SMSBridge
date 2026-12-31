import json
import threading
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from sms import ringcentral as rc

SETTINGS = {"rc_client_id": "id", "rc_client_secret": "secret", "rc_jwt": "jwt",
            "from_number": "+16045550100"}


@pytest.fixture
def server():
    fake = type("Fake", (), {})()
    fake.requests, fake.replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _handle(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            fake.requests.append((self.command, self.path, dict(self.headers), body))
            if self.path.endswith("/oauth/token"):
                code, payload = 200, {"access_token": "tok", "expires_in": 3600}
            else:
                code, payload = fake.replies.pop(0)
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Retry-After", "60")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = _handle

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    fake.url = f"http://127.0.0.1:{httpd.server_port}"
    rc._tokens.clear()
    rc._blocked_until.clear()
    yield fake
    httpd.shutdown()
    httpd.server_close()


def client(server):
    return rc.RingCentralSms(SETTINGS, server.url)


def test_send(server):
    server.replies = [(200, {"id": 555, "messageStatus": "Queued"})]
    assert client(server).send("+16045550142", "Hello") == ("555", "Queued")
    method, path, headers, body = server.requests[-1]
    assert (method, path) == ("POST", "/restapi/v1.0/account/~/extension/~/sms")
    assert headers["Authorization"] == "Bearer tok"
    assert json.loads(body) == {"from": {"phoneNumber": "+16045550100"},
                                "to": [{"phoneNumber": "+16045550142"}], "text": "Hello"}


def test_an_expired_sign_in_is_renewed_once(server):
    server.replies = [(401, {"message": "expired"}), (200, {"id": 1, "messageStatus": "Queued"})]
    assert client(server).send("+16045550142", "Hello")[0] == "1"
    assert sum(r[1].endswith("/oauth/token") for r in server.requests) == 2


def test_a_refusal_keeps_its_code_and_message(server):
    server.replies = [(400, {"message": "bad number"})]
    with pytest.raises(rc.SmsError, match="bad number") as error:
        client(server).send("+16045550142", "Hello")
    assert error.value.status == 400


def test_a_rate_limit_on_status_checks_does_not_stop_sending(server):
    server.replies = [(429, {"message": "slow down"}), (200, {"id": 2, "messageStatus": "Queued"})]
    sms = client(server)
    with pytest.raises(rc.SmsError):
        sms.status("555")
    with pytest.raises(rc.SmsError):
        sms.status("555")                      # not asked again during the penalty
    assert sms.send("+16045550142", "Hi")[0] == "2"


def test_status_and_texting_numbers(server):
    server.replies = [
        (200, {"messageStatus": "DeliveryFailed", "deliveryErrorCode": "SMS-CAR-411"}),
        (200, {"records": [{"phoneNumber": "+16045550100", "features": ["SmsSender"]},
                           {"phoneNumber": "+16045550101", "features": ["CallerId"]}]}),
    ]
    sms = client(server)
    assert sms.status("555") == ("DeliveryFailed", "SMS-CAR-411")
    assert sms.texting_numbers() == ["+16045550100"]


def test_no_answer_is_status_zero():
    rc._blocked_until.clear()
    with pytest.raises(rc.SmsError) as error:
        rc.RingCentralSms(SETTINGS, "http://127.0.0.1:1").sign_in()
    assert error.value.status == 0


@pytest.mark.parametrize("missing", list(SETTINGS))
def test_missing_settings_are_reported_before_any_request(missing):
    with pytest.raises(rc.SmsError, match="Settings"):
        rc.RingCentralSms({**SETTINGS, missing: ""}).sign_in()


def test_replies_are_inbound_texts_to_our_number(server):
    ours = {"phoneNumber": "+16045550100"}

    def record(number, sender, to, when, **extra):
        return {"id": number, "from": {"phoneNumber": sender}, "to": [to],
                "creationTime": when, **extra}

    server.replies = [
        (200, {"paging": {"totalPages": 2}, "records": [
            record(9, "+16045550142", ours, "2026-12-31T18:02:11.000Z", subject="On my way")]}),
        (200, {"paging": {"totalPages": 2}, "records": [
            record(8, "+16045550143", {"phoneNumber": "+16045550999"},
                   "2026-12-31T17:00:00.000Z", subject="another line"),
            record(7, "+16045550144", ours, "2026-12-31T16:00:00.000Z")]}),
    ]
    got = client(server).replies(datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc))
    assert [(r.id, r.number, r.text) for r in got] == [
        ("9", "+16045550142", "On my way"), ("7", "+16045550144", "(picture or attachment)")]
    local = datetime(2026, 12, 31, 18, 2, 11, tzinfo=timezone.utc).astimezone()
    assert got[0].received_at == local.replace(tzinfo=None)
    method, path = server.requests[-2][:2]
    url = urllib.parse.urlsplit(path)
    assert (method, url.path) == ("GET", "/restapi/v1.0/account/~/extension/~/message-store")
    assert urllib.parse.parse_qs(url.query) == {
        "messageType": ["SMS"], "direction": ["Inbound"], "perPage": ["100"],
        "dateFrom": ["2026-12-20T08:00:00Z"], "page": ["1"]}
