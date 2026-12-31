"""Made-up patients and a sender that sends nothing: for demo mode and tests."""
from itertools import count

from db.store import MemoryStore
from db.winrx import Patient
from service import Service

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
    def __init__(self, settings):
        pass

    def sign_in(self):
        pass

    def send(self, to, body):
        return str(next(_ids)), "Queued"

    def status(self, message_id):
        return "Delivered", ""

    def texting_numbers(self):
        return ["+16045550100"]


def demo_service() -> Service:
    store = MemoryStore()
    store.save_settings({"pharmacy_name": "Demo Pharmacy", "pharmacy_phone": "604-555-0100",
                         "from_number": "+16045550100"})
    return Service(store, DemoLookup(), DemoSms, pc_name="DEMO", user="demo")
