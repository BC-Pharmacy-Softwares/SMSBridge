import customtkinter as ctk

from core.phone import pretty
from ui.tasks import log_line, run_async


class HistoryTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.service = app.service
        ctk.CTkButton(self, text="Refresh", width=100, command=self.reload).pack(
            anchor="e", pady=(0, 8))
        self.box = ctk.CTkTextbox(self, wrap="word", font=("Courier", 13))
        self.box.pack(fill="both", expand=True)
        self._shown = None
        self.reload()

    def reload(self):
        run_async(self, self.service.history, self._loaded)

    def _loaded(self, rows, error):
        if error:
            text = f"Could not read the history: {error}"
        else:
            text = "\n\n".join(
                f"{log_line(r)}\n    {pretty(r.to_number)}: {r.body}"
                + (f"\n    {r.error}" if r.error else "") for r in rows) or "No texts yet."
        self.show(text)

    def show(self, text):
        if text == self._shown:       # redrawing would jump back to the top while reading
            return
        self._shown = text
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)
        self.box.configure(state="disabled")
