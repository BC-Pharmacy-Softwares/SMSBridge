import time
import tkinter

import pytest

pytest.importorskip("customtkinter")

from config import Config
from demo import demo_service
from ui import send_tab as send_module
from ui.app import App
from ui.popup import ReplyPopup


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


def text_and_reply(app):
    patient = app.service.find("RCPT9000000890")
    app.service.send(patient.cell, "Ready for pickup", patient)
    app.replies_tab.reload()
    wait_for(app, lambda: app.popup)


def test_a_reply_pops_up_once_and_is_listed(app):
    text_and_reply(app)
    assert "JANE SAMPLE" in app.popup.label.cget("text")
    assert "Thanks" in app.popup.label.cget("text")
    listed = app.replies_tab.box.get("1.0", "end")
    assert "Thanks" in listed and "Ready for pickup" in listed
    app.close_popup()
    assert app.popup is None and app.pc_config.replies_seen
    app.new_replies(app.service.replies())
    assert app.popup is None


def test_the_popup_can_open_the_replies(app):
    text_and_reply(app)
    app.open_replies()
    assert app.tabs.get() == "Replies" and app.popup is None


def test_the_popup_hands_the_keyboard_back_to_the_scan_box(app, monkeypatch):
    stole = []

    def like_windows(popup):          # Windows gives a newly shown window the keyboard
        tkinter.Toplevel.deiconify(popup)
        popup.update()                # on screen first, or it can't take the keyboard
        popup.focus_force()
        popup.update()
        stole.append(str(popup.focus_displayof()))

    monkeypatch.setattr(ReplyPopup, "deiconify", like_windows)
    app.deiconify()
    started = time.time()          # let the window's own start-up focus_set run first
    while time.time() - started < 0.4:
        app.update()
    app.send_tab.scan.focus_force()
    app.update()
    before = app.focus_displayof()
    if before is None:
        pytest.skip("this session can't give a window the keyboard")
    text_and_reply(app)
    end = time.time() + 0.4
    while time.time() < end:
        app.update()
    if stole != [str(app.popup)]:
        pytest.skip("the pop-up could not be given the keyboard here")
    assert app.focus_displayof() == before


def go_to(app, tab):
    app.tabs.set(tab)
    app.tab_changed()


def settings_shown(app):
    return app.settings_tab._parent_frame.winfo_manager() == "pack"


def set_password(app, password, again=None):
    for key, text in (("new_lock", password), ("new_lock_again", again or password)):
        box = app.settings_tab.entries[key]
        box.delete(0, "end")
        box.insert(0, text)
    app.settings_tab.on_set_password()


def unlock(app, password):
    app.lock.entry.delete(0, "end")
    app.lock.entry.insert(0, password)
    app.lock.unlock()


def test_settings_lock_when_you_leave_the_tab(app):
    go_to(app, "Settings")
    assert settings_shown(app)
    set_password(app, "1234")
    wait_for(app, lambda: app.pc_config.settings_lock)
    assert settings_shown(app)                  # not thrown out while setting it
    go_to(app, "Send")
    go_to(app, "Settings")
    assert not settings_shown(app)
    unlock(app, "9999")
    assert not settings_shown(app) and "Wrong" in app.lock.status.cget("text")
    unlock(app, "1234")
    assert settings_shown(app)


def test_another_pc_picks_up_the_password_and_keeps_it_offline(app):
    app.service.set_settings_password("1234")           # set on some other PC
    app.lock.refresh()
    wait_for(app, lambda: not settings_shown(app))

    def unreachable():
        raise RuntimeError("no database")

    app.service.settings_lock = unreachable
    app.lock.refresh()
    end = time.time() + 0.3
    while time.time() < end:
        app.update()
    assert not settings_shown(app) and app.pc_config.settings_lock


def test_removing_the_password_opens_settings_again(app):
    app.service.set_settings_password("1234")
    app.lock.refresh()
    wait_for(app, lambda: not settings_shown(app))
    app.service.set_settings_password("")
    app.lock.refresh()
    wait_for(app, lambda: settings_shown(app))


def test_a_password_set_elsewhere_locks_an_open_settings_screen(app):
    go_to(app, "Settings")
    app.service.set_settings_password("1234")
    app.lock.refresh()
    wait_for(app, lambda: not settings_shown(app))


def test_a_mistyped_new_password_is_not_saved(app):
    go_to(app, "Settings")
    set_password(app, "1234", again="1243")
    assert "match" in app.settings_tab.lock_status.cget("text")
    assert app.service.settings_lock() == ""
