import logging
import webbrowser
from datetime import datetime, timedelta

import customtkinter as ctk

import updater
from ui.history_tab import HistoryTab
from ui.lock import SettingsLock
from ui.popup import ReplyPopup
from ui.replies_tab import RepliesTab
from ui.send_tab import SendTab
from ui.settings_tab import SettingsTab
from ui.tasks import run_async
from ui.templates_tab import TemplatesTab
from version import __version__

POLL_MS = 30_000
logger = logging.getLogger(__name__)


class App(ctk.CTk):
    def __init__(self, pc_config, service, demo=False):
        super().__init__()
        # not "self.config": Tk already has a method with that name
        self.pc_config, self.service, self.demo = pc_config, service, demo
        self.popup = None
        self._newest_reply = self._announced = datetime.min
        self.title(f"SMSBridge v{__version__}" + ("  (DEMO: nothing is sent)" if demo else ""))
        self.geometry("900x720")
        self.minsize(760, 600)

        self.tabs = ctk.CTkTabview(self, command=self.tab_changed)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=8)
        self.send_tab = self._add("Send", SendTab)
        self.history_tab = self._add("History", HistoryTab)
        self.replies_tab = self._add("Replies", RepliesTab)
        self.templates_tab = self._add("Templates", TemplatesTab)
        self.settings_tab = self._add("Settings", SettingsTab)
        self.lock = SettingsLock(self.tabs.tab("Settings"), self)
        self.lock.lock()
        self.lock.refresh()

        self.after(200, self.send_tab.scan.focus_set)
        self.after(POLL_MS, self._poll)
        if not demo:
            run_async(self, updater.check_for_update, self._update_found)

    def _add(self, name, tab_class):
        tab = tab_class(self.tabs.add(name), self)
        tab.pack(fill="both", expand=True)
        return tab

    def tab_changed(self):
        if self.tabs.get() == "Settings":
            self.lock.refresh()
        else:
            self.lock.lock()         # locks again as soon as Settings is left

    def templates_changed(self):
        self.send_tab.reload()

    def shared_changed(self):
        self.send_tab.reload()
        self.templates_tab.reload()

    def _poll(self):
        run_async(self, self.service.refresh_open, self._polled)

    def _polled(self, _changed, error):
        if error:
            logger.warning("Status check failed: %s", type(error).__name__)
        self.send_tab.refresh_recent()
        self.history_tab.reload()
        self.replies_tab.reload()
        self.lock.refresh()
        self.after(POLL_MS, self._poll)

    # ── Replies ──────────────────────────────────────────────────────────────
    def new_replies(self, replies):
        """Pop up what this PC has not dismissed yet. replies is newest first."""
        try:
            seen = datetime.fromisoformat(self.pc_config.replies_seen)
        except ValueError:                       # first run: only the last day is news
            seen = datetime.now() - timedelta(days=1)
        unseen = [r for r in replies if r.received_at > seen]
        if not unseen or unseen[0].received_at <= self._announced:
            return
        self._announced = self._newest_reply = unseen[0].received_at
        if self.popup is None:
            self.popup = ReplyPopup(self, self.open_replies, self.close_popup)
        self.popup.show(unseen)

    def close_popup(self):
        if self.popup is None:
            return
        self.popup.destroy()
        self.popup = None
        self.pc_config.replies_seen = self._newest_reply.isoformat()
        if not self.demo:
            self.pc_config.save()

    def open_replies(self):
        self.close_popup()
        self.tabs.set("Replies")
        self.tab_changed()
        self.deiconify()
        self.lift()

    def _update_found(self, result, error):
        if error or not result[0]:
            return
        _available, version, url = result
        ctk.CTkButton(self, text=f"Version {version} is available. Download",
                      command=lambda: webbrowser.open(url)).pack(before=self.tabs, pady=(8, 0))
