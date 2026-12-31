from core.phone import pretty
from ui.history_tab import HistoryTab
from ui.tasks import run_async


def _block(reply) -> str:
    who = reply.patient_name or "Unknown"
    text = f"{reply.received_at:%b %d %H:%M}  {who}  {pretty(reply.number)}\n    {reply.text}"
    if reply.sent_text:
        text += f"\n    In reply to: {reply.sent_text}"
    return text


class RepliesTab(HistoryTab):
    """Texts patients sent back, read from TELUS each time. SMSBridge does not store them."""

    def __init__(self, master, app):
        self.app = app
        super().__init__(master, app)

    def reload(self):
        run_async(self, self.service.replies, self._loaded)

    def _loaded(self, replies, error):
        if error:
            self.show(f"Could not check for replies: {error}")
            return
        self.show("\n\n".join(_block(r) for r in replies) or "No replies in the last 14 days.")
        self.app.new_replies(replies)
