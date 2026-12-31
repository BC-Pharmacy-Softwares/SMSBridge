from datetime import datetime, timedelta, timezone

import pytest

from db.store import MemoryStore
from demo import DemoLookup
from service import AlreadySent, Blocked, Service
from sms.ringcentral import Reply, SmsError

CELL = "(604) 555-0142"


class FakeSms:
    sent: list = []
    sign_in_error = send_error = None
    delivery = ("Delivered", "")

    def __init__(self, settings):
        pass

    def sign_in(self):
        if FakeSms.sign_in_error:
            raise FakeSms.sign_in_error

    def send(self, to, body):
        if FakeSms.send_error:
            raise FakeSms.send_error
        FakeSms.sent.append((to, body))
        return str(len(FakeSms.sent)), "Queued"

    def status(self, message_id):
        return FakeSms.delivery


@pytest.fixture
def service():
    FakeSms.sent, FakeSms.sign_in_error, FakeSms.send_error = [], None, None
    return Service(MemoryStore(), DemoLookup(), FakeSms, pc_name="PC1", user="staff")


def test_send_is_recorded(service):
    patient = service.find("RCPT9000000890")
    assert service.send(CELL, " Hello ", patient) == "Queued"
    row = service.history()[0]
    assert FakeSms.sent == [("+16045550142", "Hello")]
    assert (row.phn, row.patient_name, row.status, row.rc_message_id) == \
        ("9000000890", "JANE SAMPLE", "Queued", "1")


@pytest.mark.parametrize("number, body", [("12", "Hello"), (CELL, " "),
                                          (CELL, "RCPT9000000890")])
def test_bad_input_sends_nothing(service, number, body):
    with pytest.raises(ValueError):
        service.send(number, body)
    assert not FakeSms.sent and not service.history()


def test_do_not_text_is_obeyed(service):
    service.set_blocked("604-555-0142", True)
    assert service.is_blocked(CELL)
    with pytest.raises(Blocked):
        service.send(CELL, "Hello")
    assert not FakeSms.sent


def test_a_repeat_needs_confirmation(service):
    service.send(CELL, "Hello")
    with pytest.raises(AlreadySent):
        service.send(CELL, "Hello")
    service.send(CELL, "Hello", again=True)
    assert len(FakeSms.sent) == 2


def test_failed_sign_in_records_nothing(service):
    FakeSms.sign_in_error = SmsError("wrong JWT", 401)
    with pytest.raises(SmsError):
        service.send(CELL, "Hello")
    assert not service.history()


@pytest.mark.parametrize("code", [0, 503])
def test_no_clear_answer_is_unknown_and_guards_against_resending(service, code):
    FakeSms.send_error = SmsError("timed out", code)
    with pytest.raises(SmsError, match="TELUS app"):
        service.send(CELL, "Hello")
    assert service.history()[0].status == "Unknown"
    FakeSms.send_error = None
    with pytest.raises(AlreadySent):
        service.send(CELL, "Hello")


def test_a_refusal_is_failed_and_can_be_retried(service):
    FakeSms.send_error = SmsError("bad number", 400)
    with pytest.raises(SmsError, match="bad number"):
        service.send(CELL, "Hello")
    assert service.history()[0].status == "Failed"
    FakeSms.send_error = None
    assert service.send(CELL, "Hello") == "Queued"


def test_delivery_status_is_picked_up(service):
    service.send(CELL, "Hello")
    assert service.refresh_open() == 1
    assert service.history()[0].status == "Delivered"


def test_scan_errors(service):
    with pytest.raises(ValueError):
        service.find("HELLO")
    with pytest.raises(LookupError):
        service.find("9000000999")


def test_template_names_are_unique(service):
    with pytest.raises(ValueError):
        service.save_template(0, "refill due", "x")
    with pytest.raises(ValueError):
        service.save_template(0, "Custom", "x")
    assert service.save_template(0, "Flu shots", "Flu shots are in.")


class InboxSms(FakeSms):
    inbox: list = []
    since = None

    def replies(self, since):
        InboxSms.since = since
        return list(InboxSms.inbox)


def test_replies_are_matched_to_the_text_they_answer(service):
    service.sms_factory = InboxSms
    service.send(CELL, "Ready for pickup", service.find("RCPT9000000890"))
    service.store.save_settings({"from_number": "+16045550100"})
    now = datetime.now()
    InboxSms.inbox = [Reply("1", "+16045550199", "who is this", now - timedelta(hours=1)),
                      Reply("2", "+16045550142", "On my way", now + timedelta(seconds=5))]
    newest, other = service.replies()
    assert (newest.text, newest.patient_name, newest.sent_text) == \
        ("On my way", "JANE SAMPLE", "Ready for pickup")
    assert (other.patient_name, other.sent_text) == ("", "")
    assert InboxSms.since < datetime.now(timezone.utc) - timedelta(days=13)


def test_no_replies_are_asked_for_before_a_number_is_picked(service):
    service.sms_factory = InboxSms
    InboxSms.inbox = [Reply("1", "+16045550142", "Hi", datetime.now())]
    assert service.replies() == []


def test_the_settings_password_is_shared_and_not_stored_as_typed(service):
    assert service.settings_lock() == ""
    stored = service.set_settings_password("1234")
    assert service.settings_lock() == stored and "1234" not in stored
    with pytest.raises(ValueError, match="4"):
        service.set_settings_password("12")
    assert service.settings_lock() == stored
    service.set_settings_password("")
    assert service.settings_lock() == ""
