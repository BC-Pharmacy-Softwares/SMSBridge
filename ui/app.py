import logging
import webbrowser

import customtkinter as ctk

import updater
from ui.history_tab import HistoryTab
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
        self.title(f"SMSBridge v{__version__}" + ("  (DEMO: nothing is sent)" if demo else ""))
        self.geometry("900x720")
        self.minsize(760, 600)

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=8)
        self.send_tab = self._add("Send", SendTab)
        self.history_tab = self._add("History", HistoryTab)
        self.templates_tab = self._add("Templates", TemplatesTab)
        self.settings_tab = self._add("Settings", SettingsTab)

        self.after(200, self.send_tab.scan.focus_set)
        self.after(POLL_MS, self._poll)
        if not demo:
            run_async(self, updater.check_for_update, self._update_found)

    def _add(self, name, tab_class):
        tab = tab_class(self.tabs.add(name), self)
        tab.pack(fill="both", expand=True)
        return tab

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
        self.after(POLL_MS, self._poll)

    def _update_found(self, result, error):
        if error or not result[0]:
            return
        _available, version, url = result
        ctk.CTkButton(self, text=f"Version {version} is available. Download",
                      command=lambda: webbrowser.open(url)).pack(before=self.tabs, pady=(8, 0))
