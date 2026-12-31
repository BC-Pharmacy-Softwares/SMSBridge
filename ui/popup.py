"""A small window for new replies. It must not take the keyboard from a scan in progress."""
import tkinter

import customtkinter as ctk

from core.phone import pretty

SHOWN = 3


def _focused(app):
    try:
        return app.focus_displayof()      # None while SMSBridge is not the app in use
    except KeyError:                      # Tk quirk while a drop-down list is open
        return None


def _short(text: str) -> str:
    return text if len(text) <= 160 else text[:157] + "..."


class ReplyPopup(tkinter.Toplevel):
    def __init__(self, app, on_open, on_close):
        super().__init__(app)
        self.withdraw()
        self.app = app
        self.title("SMSBridge: new reply")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", on_close)
        body = ctk.CTkFrame(self, corner_radius=0)
        body.pack(fill="both", expand=True)
        self.label = ctk.CTkLabel(body, text="", justify="left", anchor="w", wraplength=320,
                                  font=("", 14))
        self.label.pack(fill="x", padx=16, pady=(14, 10))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(row, text="Open replies", command=on_open).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="Close", command=on_close).pack(side="right")

    def show(self, replies):
        had_focus = _focused(self.app)
        lines = [f"{r.patient_name or pretty(r.number)}\n{_short(r.text)}"
                 for r in replies[:SHOWN]]
        if len(replies) > SHOWN:
            lines.append(f"and {len(replies) - SHOWN} more")
        self.label.configure(text="\n\n".join(lines))
        self.update_idletasks()          # measure before placing it at the bottom right
        x = self.winfo_screenwidth() - self.winfo_reqwidth() - 24
        y = self.winfo_screenheight() - self.winfo_reqheight() - 90
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.attributes("-topmost", True)
        self.app.bell()
        if had_focus:
            had_focus.focus_force()                  # at once, mid-scan matters
            self.after(100, had_focus.focus_force)   # and again: Windows moves it late
