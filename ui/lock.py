"""Shown in place of Settings until the settings password is typed."""
import customtkinter as ctk

from core.lock import check_password
from ui.tasks import run_async, say


class SettingsLock(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.locked = app, False
        self._changes = 0          # a read that started before a change here is stale
        ctk.CTkLabel(self, text="Settings are locked", font=("", 16, "bold")).pack(pady=(60, 8))
        self.entry = ctk.CTkEntry(self, width=260, show="•")
        self.entry.pack()
        self.entry.bind("<Return>", lambda _e: self.unlock())
        ctk.CTkButton(self, text="Unlock", command=self.unlock).pack(pady=8)
        self.status = ctk.CTkLabel(self, text="")
        self.status.pack()

    def lock(self):
        """Hide Settings if a password is set."""
        if not self.app.pc_config.settings_lock:
            self.open()
            return
        self.locked = True
        self.entry.delete(0, "end")
        say(self.status, "")
        self.app.settings_tab.pack_forget()
        self.pack(fill="both", expand=True)

    def open(self):
        self.locked = False
        self.pack_forget()
        self.app.settings_tab.pack(fill="both", expand=True)

    def unlock(self):
        if check_password(self.entry.get(), self.app.pc_config.settings_lock):
            self.open()
        else:
            self.entry.delete(0, "end")
            say(self.status, "Wrong password.", problem=True)

    def remember(self, value: str):
        """Kept on this PC too, so Settings stay locked when the database is unreachable."""
        self._changes += 1
        self.app.pc_config.settings_lock = value
        if not self.app.demo:
            self.app.pc_config.save()

    def refresh(self):
        asked = self._changes
        run_async(self, self.app.service.settings_lock,
                  lambda value, error: self._loaded(asked, value, error))

    def _loaded(self, asked, value, error):
        if error or asked != self._changes or value == self.app.pc_config.settings_lock:
            return
        self.remember(value)       # it was set, changed or removed on another PC
        self.lock()
