import customtkinter as ctk

from core.phone import to_e164
from db.store import ensure_schema
from ui.tasks import run_async, say

PC_FIELDS = (("sql_server", "SQL Server"), ("winrx_database", "WinRx database"),
             ("store_database", "SMSBridge database"),
             ("sql_username", "SQL username (blank = Windows sign-in)"),
             ("sql_password", "SQL password"))
SHARED_FIELDS = (("pharmacy_name", "Pharmacy name"), ("pharmacy_phone", "Pharmacy phone"),
                 ("rc_client_id", "TELUS Client ID"), ("rc_client_secret", "Client Secret"),
                 ("rc_jwt", "JWT"))
SECRET = {"sql_password", "rc_client_secret", "rc_jwt", "new_lock", "new_lock_again"}


class SettingsTab(ctk.CTkScrollableFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.service = app, app.service
        self._shared_loaded = False
        self.entries: dict = {}

        self._heading("This PC")
        for key, label in PC_FIELDS:
            self._field(key, label, getattr(app.pc_config, key))
        self._buttons(("Save and test", self.on_test), ("Set up shared database", self.on_setup))
        self.pc_status = self._status()

        self._heading("Shared by all PCs")
        for key, label in SHARED_FIELDS:
            self._field(key, label, "")
        ctk.CTkLabel(self, text="Sending number", anchor="w").pack(fill="x")
        self.from_number = ctk.CTkComboBox(self, width=260, values=[""])
        self.from_number.pack(anchor="w")
        self.from_number.set("")
        self._buttons(("Find texting numbers", self.on_numbers),
                      ("Save shared settings", self.on_save))
        self.shared_status = self._status()

        self._heading("Lock these settings")
        self._field("new_lock", "New settings password (leave both blank to remove it)", "")
        self._field("new_lock_again", "Type it again", "")
        self._buttons(("Set password", self.on_set_password))
        self.lock_status = self._status()
        self.load_shared()

    # ── Layout ───────────────────────────────────────────────────────────────
    def _heading(self, text):
        ctk.CTkLabel(self, text=text, anchor="w", font=("", 16, "bold")).pack(
            fill="x", pady=(12, 4))

    def _field(self, key, label, value):
        ctk.CTkLabel(self, text=label, anchor="w").pack(fill="x")
        entry = ctk.CTkEntry(self, show="•" if key in SECRET else "")
        entry.pack(fill="x", pady=(0, 4))
        if value:
            entry.insert(0, value)
        self.entries[key] = entry

    def _buttons(self, *buttons):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=8)
        for text, command in buttons:
            ctk.CTkButton(row, text=text, command=command).pack(side="left", padx=(0, 8))

    def _status(self):
        label = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=780)
        label.pack(fill="x")
        return label

    # ── This PC ──────────────────────────────────────────────────────────────
    def _apply_pc(self):
        for key, _label in PC_FIELDS:
            value = self.entries[key].get()
            setattr(self.app.pc_config, key, value if key == "sql_password" else value.strip())
        self.app.pc_config.fill_blanks()
        for key in ("winrx_database", "store_database"):     # show what will really be used
            self.entries[key].delete(0, "end")
            self.entries[key].insert(0, getattr(self.app.pc_config, key))
        if not self.app.demo:
            self.app.pc_config.save()

    def on_test(self):
        self._apply_pc()
        say(self.pc_status, "Testing…")

        def done(result, error):
            say(self.pc_status, str(error or result), problem=bool(error))
            if not error:
                self.load_shared()
                self.app.shared_changed()

        run_async(self, self.service.test_connection, done)

    def on_setup(self):
        if self.app.demo:
            say(self.pc_status, "Demo mode: nothing to set up.")
            return
        self._apply_pc()
        say(self.pc_status, "Setting up…")

        def done(_result, error):
            say(self.pc_status, str(error) if error else "The shared database is ready.",
                problem=bool(error))
            if not error:
                self.load_shared()
                self.app.shared_changed()

        run_async(self, lambda: ensure_schema(self.app.pc_config), done)

    # ── Shared ───────────────────────────────────────────────────────────────
    def load_shared(self):
        run_async(self, self.service.settings, self._shared)

    def _shared(self, values, error):
        if error:
            say(self.shared_status, f"Could not read shared settings: {error}", problem=True)
            return
        for key, _label in SHARED_FIELDS:
            self.entries[key].delete(0, "end")
            if values.get(key):
                self.entries[key].insert(0, values[key])
        self.from_number.set(values.get("from_number", ""))
        self._shared_loaded = True

    def _shared_values(self):
        values = {key: self.entries[key].get().strip() for key, _label in SHARED_FIELDS}
        values["from_number"] = to_e164(self.from_number.get())
        return values

    def on_save(self):
        if not self._shared_loaded:       # saving empty boxes would wipe the sign-in
            say(self.shared_status, "Connect to the shared database first.", problem=True)
            return
        values = self._shared_values()

        def done(_result, error):
            say(self.shared_status, str(error) if error else "Saved for all PCs.",
                problem=bool(error))
            if not error:
                self.app.shared_changed()

        run_async(self, lambda: self.service.save_settings(values), done)

    def on_set_password(self):
        password = self.entries["new_lock"].get()
        if password != self.entries["new_lock_again"].get():
            say(self.lock_status, "The two passwords don't match.", problem=True)
            return

        def done(value, error):
            if error:
                say(self.lock_status, str(error), problem=True)
                return
            self.entries["new_lock"].delete(0, "end")
            self.entries["new_lock_again"].delete(0, "end")
            self.app.lock.remember(value)
            say(self.lock_status, "Password set. Settings lock when you leave this tab."
                if value else "Password removed.")

        run_async(self, lambda: self.service.set_settings_password(password), done)

    def on_numbers(self):
        sms = self.service.sms_factory(self._shared_values())
        say(self.shared_status, "Checking…")

        def done(numbers, error):
            if error:
                say(self.shared_status, str(error), problem=True)
            elif not numbers:
                say(self.shared_status, "No number on this sign-in can text yet.", problem=True)
            else:
                self.from_number.configure(values=numbers)
                self.from_number.set(numbers[0])
                say(self.shared_status, "Pick a number, then save.")

        run_async(self, sms.texting_numbers, done)
