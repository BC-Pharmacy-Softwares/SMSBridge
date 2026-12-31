"""Keep the window responsive: slow work runs off the UI thread."""
import threading

from core.phone import pretty

NORMAL = ("gray10", "gray90")
PROBLEM = ("#B00020", "#FF6B6B")


def run_async(widget, work, done) -> None:
    """Run work() in a thread, then call done(result, error) on the UI thread."""
    box: list = []

    def target():
        try:
            box.append((work(), None))
        except Exception as e:
            box.append((None, e))

    def check():
        if box:
            done(*box[0])
        else:
            widget.after(50, check)

    threading.Thread(target=target, daemon=True).start()
    widget.after(50, check)


def say(label, text: str, problem: bool = False) -> None:
    label.configure(text=text, text_color=PROBLEM if problem else NORMAL)


def log_line(entry) -> str:
    who = entry.patient_name or pretty(entry.to_number)
    return f"{entry.created_at:%b %d %H:%M}  {entry.status:<14} {who}  ({entry.pc_name})"
