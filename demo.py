"""Made-up patients and a sender that sends nothing: for demo mode and tests."""
from datetime import datetime
from itertools import count

from db.store import MemoryStore
from db.winrx import Patient
from service import Service
from sms.ringcentral import Reply

_ids = count(1)


class DemoLookup:
    patients = {
        "9000000890": Patient("9000000890", "SAMPLE", "JANE", "+16045550142"),
        "9000000001": Patient("9000000001", "EXAMPLE", "SAM", home="+16045550143"),
    }

    def find(self, scan):
        return self.patients.get("9000000890" if scan.rx else scan.phn)

    def ping(self):
        pass


class DemoSms:
    outbox: dict = {}     # number → when we last texted it

    def __init__(self, settings):
        pass

    def sign_in(self):
        pass

    def send(self, to, body):
        DemoSms.outbox[to] = datetime.now()
        return str(next(_ids)), "Queued"

    def replies(self, since):
        return [Reply(f"demo-{to}", to, "Thanks, I'll be in today.", when)
                for to, when in DemoSms.outbox.items()]

    def status(self, message_id):
        return "Delivered", ""

    def texting_numbers(self):
        return ["+16045550100"]


def demo_service() -> Service:
    DemoSms.outbox.clear()
    store = MemoryStore()
    store.save_settings({"pharmacy_name": "Demo Pharmacy", "pharmacy_phone": "604-555-0100",
                         "from_number": "+16045550100"})
    return Service(store, DemoLookup(), DemoSms, pc_name="DEMO", user="demo")
