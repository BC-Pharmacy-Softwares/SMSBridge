import json
import threading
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
