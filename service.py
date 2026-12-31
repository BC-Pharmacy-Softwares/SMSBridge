"""The rules for sending: checks first, a history row, then the text."""
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from core.lock import hash_password
from core.message import first_name, problem, render
from core.phone import to_e164
from core.scan import parse_scan
from db.store import NOT_SENT, Template
from sms.ringcentral import RingCentralSms, SmsError

logger = logging.getLogger(__name__)     # never log names, numbers or message text
REPLY_DAYS = 14


class Blocked(Exception):
    pass


class AlreadySent(Exception):
    def __init__(self, entry):
        super().__init__("This message was already sent")
        self.entry = entry


class Service:
    def __init__(self, store, lookup, sms_factory=RingCentralSms, pc_name="", user=""):
        self.store, self.lookup, self.sms_factory = store, lookup, sms_factory
        self.pc_name, self.user = pc_name[:64], user[:64]

    # ── Patient ──────────────────────────────────────────────────────────────
    def find(self, text: str):
        patient = self.lookup.find(parse_scan(text))
        if patient is None:
            raise LookupError("No patient in WinRx for that barcode")
        return patient

    @staticmethod
    def compose(body: str, patient, settings: dict) -> str:
        return render(body, first_name(patient.given if patient else ""),
                      settings.get("pharmacy_name", ""), settings.get("pharmacy_phone", ""))

    # ── Sending ──────────────────────────────────────────────────────────────
    def send(self, number: str, body: str, patient=None, again: bool = False) -> str:
        to = to_e164(number)
        if not to:
            raise ValueError("Enter a 10-digit Canadian or US number")
        body = body.strip()
        issue = problem(body)
        if issue:
            raise ValueError(issue)
        if self.store.is_blocked(to):
            raise Blocked("This number is marked Do not text")
        earlier = self.store.recent_duplicate(to, body)
        if earlier and not again:
            raise AlreadySent(earlier)

        sms = self.sms_factory(self.store.settings())
        sms.sign_in()              # nothing is recorded or sent if this fails
        log_id = self.store.add_log(patient.phn if patient else "",
                                    patient.name if patient else "",
                                    to, body, self.pc_name, self.user)
        try:
            message_id, status = sms.send(to, body)
        except SmsError as e:
            unsure = e.status == 0 or e.status >= 500
            self._record(log_id, "Unknown" if unsure else "Failed", error=str(e))
            if unsure:
                raise SmsError("No clear answer from RingCentral. Check the TELUS app before "
                               "sending again.", e.status) from e
            raise
        self._record(log_id, status, message_id)
        return status

    def _record(self, log_id, status, message_id="", error="") -> None:
        try:
            self.store.update_log(log_id, status, message_id, error)
        except Exception as e:     # the text may be gone already, so don't report it as failed
            logger.warning("History row %s not updated to %s (%s)", log_id, status,
                           type(e).__name__)

    def refresh_open(self) -> int:
        rows = self.store.open_messages(self.pc_name)
        if not rows:
            return 0
        sms = self.sms_factory(self.store.settings())
        changed = 0
        for row in rows:
            status, code = sms.status(row.rc_message_id)
            if status and status != row.status:
                self._record(row.id, status, error=code)
                changed += 1
        return changed

    # ── Replies ──────────────────────────────────────────────────────────────
    def replies(self) -> list:
        """Newest first, with the patient and the text of ours each one most likely answers."""
        settings = self.store.settings()
        if not settings.get("from_number"):
            return []
        since = datetime.now(timezone.utc) - timedelta(days=REPLY_DAYS)
        found = self.sms_factory(settings).replies(since)
        if not found:
            return []
        sent = [e for e in self.store.history(500) if e.status not in NOT_SENT]     # newest first
        matched = []
        for reply in sorted(found, key=lambda r: r.received_at, reverse=True):
            latest = reply.received_at + timedelta(minutes=5)     # the two clocks may differ
            ours = next((e for e in sent
                         if e.to_number == reply.number and e.created_at <= latest), None)
            matched.append(replace(reply, patient_name=ours.patient_name, sent_text=ours.body)
                           if ours else reply)
        return matched

    # ── Do not text ──────────────────────────────────────────────────────────
    def is_blocked(self, number: str) -> bool:
        to = to_e164(number)
        return bool(to) and self.store.is_blocked(to)

    def set_blocked(self, number: str, blocked: bool, patient=None) -> None:
        to = to_e164(number)
        if not to:
            raise ValueError("Enter a 10-digit number first")
        self.store.set_blocked(to, blocked, patient.phn if patient else "", self.user)

    # ── Templates, settings, history ─────────────────────────────────────────
    def templates(self):
        return self.store.templates()

    def save_template(self, template_id: int, name: str, body: str) -> int:
        name, body = name.strip(), body.strip()
        if not name or not body:
            raise ValueError("A template needs a name and a message")
        taken = {t.name.lower() for t in self.store.templates() if t.id != template_id}
        if name.lower() in taken | {"custom", "+ new"}:
            raise ValueError("Choose a different template name")
        return self.store.save_template(Template(template_id, name, body))

    def delete_template(self, template_id: int) -> None:
        self.store.delete_template(template_id)

    def settings(self) -> dict:
        return self.store.settings()

    def save_settings(self, values: dict) -> None:
        self.store.save_settings(values)

    def settings_lock(self) -> str:
        return self.store.settings().get("settings_lock", "")

    def set_settings_password(self, password: str) -> str:
        """Blank removes it. Returns what was stored."""
        if password and len(password) < 4:
            raise ValueError("Use at least 4 characters")
        value = hash_password(password) if password else ""
        self.store.save_settings({"settings_lock": value})
        return value

    def history(self, limit: int = 200):
        return self.store.history(limit)

    def test_connection(self) -> str:
        self.lookup.ping()
        self.store.settings()
        return "Connected to WinRx and the SMSBridge database."
