"""Send screen: scan, check the patient and number, pick a template, send."""
import tkinter.messagebox as messagebox

import customtkinter as ctk

from core.message import sms_length
from core.phone import pretty, to_e164
from service import AlreadySent
from ui.tasks import log_line, run_async, say

CUSTOM = "Custom"


class SendTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.service = app, app.service
        self.patient = None
        self._templates: dict = {}
        self._settings: dict = {}
        self._lookup = 0          # the newest scan wins
        self._busy = False

        self.scan = ctk.CTkEntry(self, height=40, placeholder_text="Scan receipt or type PHN")
        self.scan.pack(fill="x", pady=(0, 10))
        self.scan.bind("<Return>", lambda _e: self.on_scan())

        self.name_label = ctk.CTkLabel(self, text="No patient", anchor="w", font=("", 18, "bold"))
        self.name_label.pack(fill="x")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=4)
        self.number = ctk.CTkEntry(row, width=200, placeholder_text="Cell number")
        self.number.pack(side="left")
        self.number.bind("<FocusOut>", lambda _e: self.show_blocked())
        self.number_note = ctk.CTkLabel(row, text="")
        self.number_note.pack(side="left", padx=10)

        self.template_bar = ctk.CTkSegmentedButton(self, values=[CUSTOM], command=self.on_template)
        self.template_bar.pack(anchor="w", pady=8)
        self.message = ctk.CTkTextbox(self, height=110, wrap="word")
        self.message.pack(fill="x")
        self.message.bind("<KeyRelease>", lambda _e: self.update_counter())

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", pady=8)
        self.counter = ctk.CTkLabel(bottom, text="")
        self.counter.pack(side="left")
        self.send_button = ctk.CTkButton(bottom, text="Send SMS", command=self.on_send)
        self.send_button.pack(side="right")
        self.blocked = ctk.CTkCheckBox(bottom, text="Do not text this number",
                                       command=self.on_blocked)
        self.blocked.pack(side="right", padx=16)

        self.status = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=800)
        self.status.pack(fill="x")
        ctk.CTkLabel(self, text="Recent texts, all PCs", anchor="w").pack(fill="x", pady=(12, 0))
        self.recent = ctk.CTkLabel(self, text="", anchor="w", justify="left")
        self.recent.pack(fill="x")

        self.reload()
        self.refresh_recent()

    # ── Data for the screen ──────────────────────────────────────────────────
    def reload(self):
        run_async(self, lambda: (self.service.templates(), self.service.settings()), self._reloaded)

    def _reloaded(self, result, error):
        if error:
            say(self.status, f"Not connected. Open Settings. ({error})", problem=True)
            return
        templates, self._settings = result
        self._templates = {t.name: t.body for t in templates}
        names = [*self._templates, CUSTOM]
        self.template_bar.configure(values=names)
        if self.template_bar.get() not in names:
            self.template_bar.set(names[0])

    def refresh_recent(self):
        run_async(self, lambda: self.service.history(5), self._recent)

    def _recent(self, rows, error):
        if not error:
            self.recent.configure(text="\n".join(log_line(r) for r in rows))

    # ── Fields ───────────────────────────────────────────────────────────────
    def set_number(self, value: str):
        self.number.delete(0, "end")
        if value:
            self.number.insert(0, pretty(value))

    def set_message(self, text: str):
        self.message.delete("1.0", "end")
        self.message.insert("1.0", text)
        self.update_counter()

    def update_counter(self):
        used, texts = sms_length(self.message.get("1.0", "end").strip())
        self.counter.configure(text=f"{used} characters, {texts} text(s)" if used else "")

    def clear_patient(self):
        self.patient = None
        self.name_label.configure(text="No patient")
        self.set_number("")
        self.number_note.configure(text="")
        self.blocked.deselect()
        self.set_message("")

    def on_template(self, name: str):
        body = self._templates.get(name)
        self.set_message(self.service.compose(body, self.patient, self._settings) if body else "")

    # ── Scan ─────────────────────────────────────────────────────────────────
    def on_scan(self):
        text = self.scan.get().strip()
        if not text:
            return
        self.scan.delete(0, "end")
        self.clear_patient()          # never leave the previous patient on screen
        self._lookup += 1
        request = self._lookup
        say(self.status, "Looking up…")

        def load():
            patient = self.service.find(text)
            number = patient.cell or patient.home
            return patient, number, self.service.is_blocked(number)

        run_async(self, load, lambda result, error: self._loaded(request, result, error))

    def _loaded(self, request, result, error):
        if request != self._lookup:
            return
        if error:
            plain = isinstance(error, (ValueError, LookupError))
            say(self.status, str(error) if plain else f"Could not read WinRx: {error}", True)
            return
        self.patient, number, blocked = result
        self.name_label.configure(
            text=f"{self.patient.name}   ·   PHN ending {self.patient.phn[-4:]}")
        self.set_number(number)
        if self.patient.cell:
            note = "Cell, from WinRx"
        elif self.patient.home:
            note = "Home number. It may not receive texts."
        else:
            note = "No number in WinRx. Type one."
        self.number_note.configure(text=note)
        if blocked:
            self.blocked.select()
        self.on_template(self.template_bar.get())
        say(self.status, "")

    # ── Do not text ──────────────────────────────────────────────────────────
    def show_blocked(self):
        number = self.number.get()

        def done(blocked, error):
            if not error and number == self.number.get():
                self.blocked.select() if blocked else self.blocked.deselect()

        run_async(self, lambda: self.service.is_blocked(number), done)

    def on_blocked(self):
        number, wanted, patient = self.number.get(), bool(self.blocked.get()), self.patient

        def done(_result, error):
            if error:
                self.blocked.deselect() if wanted else self.blocked.select()
                say(self.status, str(error), problem=True)

        run_async(self, lambda: self.service.set_blocked(number, wanted, patient), done)

    # ── Send ─────────────────────────────────────────────────────────────────
    def on_send(self):
        if not self._busy:
            self._submit((self.number.get().strip(), self.message.get("1.0", "end").strip(),
                          self.patient), again=False)

    def _submit(self, args, again):
        self._busy = True
        self.send_button.configure(state="disabled")
        say(self.status, "Sending…")
        number, body, patient = args
        run_async(self, lambda: self.service.send(number, body, patient, again),
                  lambda result, error: self._sent(args, result, error))

    def _sent(self, args, status, error):
        number, _body, patient = args
        if isinstance(error, AlreadySent):
            earlier = error.entry
            question = (f"This message already went to {pretty(earlier.to_number)} at "
                        f"{earlier.created_at:%H:%M on %b %d} from {earlier.pc_name}.\n\n"
                        "Send it again?")
            if messagebox.askyesno("Already sent", question):
                self._submit(args, again=True)
                return
            say(self.status, "Not sent.")
        elif error:
            say(self.status, str(error), problem=True)
        else:
            if self.patient is patient:
                self.clear_patient()
            say(self.status, f"Text to {pretty(to_e164(number))}: {status}")
        self._busy = False
        self.send_button.configure(state="normal")
        self.scan.focus_set()
        self.refresh_recent()
