import tkinter.messagebox as messagebox

import customtkinter as ctk

from ui.tasks import run_async, say

NEW = "+ New"


class TemplatesTab(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app, self.service = app, app.service
        self._templates: dict = {}
        self._id = 0
        self.menu = ctk.CTkOptionMenu(self, values=[NEW], command=self.show)
        self.menu.pack(anchor="w")
        self.name = ctk.CTkEntry(self, placeholder_text="Template name")
        self.name.pack(fill="x", pady=8)
        self.body = ctk.CTkTextbox(self, height=120, wrap="word")
        self.body.pack(fill="x")
        ctk.CTkLabel(self, anchor="w", text="{first_name}, {pharmacy} and {phone} are filled in "
                     "for you. Never put a drug name in a text.").pack(fill="x", pady=4)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkButton(row, text="Save", command=self.on_save).pack(side="left")
        ctk.CTkButton(row, text="Delete", command=self.on_delete, fg_color="transparent",
                      border_width=1, text_color=("gray10", "gray90")).pack(side="left", padx=8)
        self.status = ctk.CTkLabel(self, text="", anchor="w")
        self.status.pack(fill="x", pady=4)
        self.reload()

    def reload(self, select: str = ""):
        run_async(self, self.service.templates,
                  lambda rows, error: self._loaded(rows, error, select))

    def _loaded(self, rows, error, select):
        if error:
            say(self.status, f"Could not read templates: {error}", problem=True)
            return
        self._templates = {t.name: t for t in rows}
        self.menu.configure(values=[*self._templates, NEW])
        name = select if select in self._templates else next(iter(self._templates), NEW)
        self.menu.set(name)
        self.show(name)

    def show(self, name: str):
        template = self._templates.get(name)
        self._id = template.id if template else 0
        self.name.delete(0, "end")
        self.body.delete("1.0", "end")
        if template:
            self.name.insert(0, template.name)
            self.body.insert("1.0", template.body)

    def on_save(self):
        template_id, name = self._id, self.name.get().strip()
        body = self.body.get("1.0", "end").strip()
        run_async(self, lambda: self.service.save_template(template_id, name, body),
                  lambda _r, error: self._changed(error, name))

    def on_delete(self):
        template_id = self._id
        if not template_id or not messagebox.askyesno(
                "Delete template", f"Delete '{self.menu.get()}' for every PC?"):
            return
        run_async(self, lambda: self.service.delete_template(template_id),
                  lambda _r, error: self._changed(error, ""))

    def _changed(self, error, select):
        if error:
            say(self.status, str(error), problem=True)
            return
        say(self.status, "Saved.")
        self.reload(select)
        self.app.templates_changed()
