"""RingCentral SMS API (sold by TELUS as Business Connect), with JWT sign-in."""
import base64
import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

SERVER = "https://platform.ringcentral.com"
SMS_PATH = "/restapi/v1.0/account/~/extension/~/sms"
MESSAGES_PATH = "/restapi/v1.0/account/~/extension/~/message-store"
MESSAGE_PATH = MESSAGES_PATH + "/"
NUMBERS_PATH = "/restapi/v1.0/account/~/extension/~/phone-number?perPage=100"

_tokens: dict = {}            # sign-in details → (token, expires_at)
_token_lock = threading.Lock()
_blocked_until: dict = {}     # rate-limit group → time; calling early restarts the penalty


class SmsError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status          # HTTP code; 0 = no answer


def _error_text(error: urllib.error.HTTPError) -> str:
    try:
        body = json.loads(error.read().decode())
        return body.get("message") or body.get("error_description") or str(error.reason)
    except Exception:
        return str(error.reason)


def _open(request: urllib.request.Request, group: str) -> dict:
    wait = _blocked_until.get(group, 0) - time.monotonic()
    if wait > 0:
        raise SmsError(f"RingCentral rate limit. Try again in {int(wait) + 1} seconds.", 429)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            retry = str(e.headers.get("Retry-After") or "")
            _blocked_until[group] = time.monotonic() + (int(retry) if retry.isdigit() else 60)
        raise SmsError(f"RingCentral error {e.code}: {_error_text(e)}", e.code) from e
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise SmsError(f"Could not reach RingCentral: {e}") from e


@dataclass(frozen=True)
class Reply:
    id: str
    number: str
    text: str
    received_at: datetime          # local time, like the history rows
    patient_name: str = ""
    sent_text: str = ""            # the text of ours it most likely answers


def _reply(record: dict) -> Reply:
    when = datetime.fromisoformat(record["creationTime"].replace("Z", "+00:00"))
    return Reply(str(record.get("id", "")), record.get("from", {}).get("phoneNumber", ""),
                 record.get("subject") or "(picture or attachment)",
                 when.astimezone().replace(tzinfo=None))


class RingCentralSms:
    def __init__(self, settings: dict, server: str = SERVER):
        self.client_id = settings.get("rc_client_id", "").strip()
        self.client_secret = settings.get("rc_client_secret", "").strip()
        self.jwt = settings.get("rc_jwt", "").strip()
        self.from_number = settings.get("from_number", "").strip()
        self.server = server

    def _token(self, refresh: bool = False) -> str:
        if not (self.client_id and self.client_secret and self.jwt):
            raise SmsError("Enter the TELUS Client ID, Client Secret and JWT in Settings", 400)
        key = (self.server, self.client_id, self.client_secret, self.jwt)
        with _token_lock:
            cached = _tokens.get(key)
            if cached and not refresh and time.monotonic() < cached[1]:
                return cached[0]
            basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
            data = _open(urllib.request.Request(
                self.server + "/restapi/oauth/token",
                data=urllib.parse.urlencode({
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": self.jwt}).encode(),
                headers={"Authorization": f"Basic {basic}",
                         "Content-Type": "application/x-www-form-urlencoded"}), "auth")
            _tokens[key] = (data["access_token"],
                            time.monotonic() + int(data.get("expires_in", 3600)) - 60)
            return data["access_token"]

    def _api(self, group: str, path: str, body: dict | None = None) -> dict:
        for refresh in (False, True):
            request = urllib.request.Request(
                self.server + path, data=None if body is None else json.dumps(body).encode())
            request.add_unredirected_header("Authorization", "Bearer " + self._token(refresh))
            if body is not None:
                request.add_header("Content-Type", "application/json")
            try:
                return _open(request, group)
            except SmsError as e:
                if e.status != 401 or refresh:     # 401 = refused before anything was sent
                    raise

    def sign_in(self) -> None:
        if not self.from_number:
            raise SmsError("Pick the sending number in Settings", 400)
        self._token()

    def send(self, to: str, body: str) -> tuple[str, str]:
        data = self._api("send", SMS_PATH, {"from": {"phoneNumber": self.from_number},
                                            "to": [{"phoneNumber": to}], "text": body})
        return str(data.get("id", "")), data.get("messageStatus", "Queued")

    def status(self, message_id: str) -> tuple[str, str]:
        data = self._api("read", MESSAGE_PATH + urllib.parse.quote(message_id))
        return data.get("messageStatus", ""), data.get("deliveryErrorCode", "")

    def texting_numbers(self) -> list[str]:
        records = self._api("numbers", NUMBERS_PATH).get("records", [])
        return [r["phoneNumber"] for r in records if "SmsSender" in r.get("features", [])]

    def replies(self, since: datetime) -> list[Reply]:
        """Texts sent to our number since then. RingCentral gives only 24 hours unless asked."""
        query = urllib.parse.urlencode({
            "messageType": "SMS", "direction": "Inbound", "perPage": 100,
            "dateFrom": since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        found, page = [], 1
        while True:
            data = self._api("read", f"{MESSAGES_PATH}?{query}&page={page}")
            found += [_reply(r) for r in data.get("records", [])
                      if any(t.get("phoneNumber") == self.from_number for t in r.get("to", []))]
            if page >= min(data.get("paging", {}).get("totalPages", 1), 5):
                return found
            page += 1
