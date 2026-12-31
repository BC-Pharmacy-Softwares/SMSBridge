import time
import tkinter

import pytest

pytest.importorskip("customtkinter")

from config import Config
from demo import demo_service
from ui import send_tab as send_module
from ui.app import App


def wait_for(app, condition, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


@pytest.fixture
def app():
    try:
        window = App(Config(), demo_service(), demo=True)
    except tkinter.TclError as e:
        pytest.skip(f"no display: {e}")
    window.withdraw()
    wait_for(window, lambda: window.send_tab._templates)
    yield window
    window.destroy()


def scan(app, text):
    app.send_tab.scan.delete(0, "end")
    app.send_tab.scan.insert(0, text)
    app.send_tab.on_scan()


def message(app):
    return app.send_tab.message.get("1.0", "end").strip()


def scan_jane(app):
    scan(app, "RCPT9000000890")
    wait_for(app, lambda: app.send_tab.patient)


def test_a_scan_fills_the_number_and_message(app):
    scan_jane(app)
    assert app.send_tab.number.get() == "(604) 555-0142"
    assert message(app).startswith("Hi Jane,")


def test_a_home_number_is_marked(app):
    scan(app, "9000000001")
    wait_for(app, lambda: app.send_tab.patient)
    assert "Home number" in app.send_tab.number_note.cget("text")


def test_send_records_the_text_and_clears_the_screen(app):
    scan_jane(app)
    app.send_tab.on_send()
    wait_for(app, lambda: not app.send_tab._busy)
    assert app.service.history()[0].to_number == "+16045550142"
    assert app.send_tab.patient is None and message(app) == ""


def test_a_bad_scan_never_leaves_the_previous_patient(app):
    scan_jane(app)
    scan(app, "HELLO")
    wait_for(app, lambda: "barcode" in app.send_tab.status.cget("text"))
    assert app.send_tab.patient is None
    assert app.send_tab.number.get() == "" and message(app) == ""


def test_a_repeat_text_asks_first(app, monkeypatch):
    asked = []
    monkeypatch.setattr(send_module.messagebox, "askyesno",
                        lambda *args: asked.append(args) or False)
    for _ in range(2):
        scan_jane(app)
        app.send_tab.on_send()
        wait_for(app, lambda: not app.send_tab._busy)
    assert len(asked) == 1 and len(app.service.history()) == 1


def test_a_cleared_database_box_goes_back_to_the_usual_name(app):
    box = app.settings_tab.entries["store_database"]
    box.delete(0, "end")
    app.settings_tab._apply_pc()
    assert app.pc_config.store_database == "SMSBridge"
    assert box.get() == "SMSBridge"
