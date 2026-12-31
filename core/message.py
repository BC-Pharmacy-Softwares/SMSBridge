"""Templates, SMS length and the checks a message must pass."""
import re

DEFAULT_TEMPLATES = (
    ("Ready for pickup", "Hi {first_name}, your prescription is ready for pickup at {pharmacy}. "
                         "Questions? Call {phone}."),
    ("Refill due", "Hi {first_name}, you have a refill coming due. Call {pharmacy} at {phone} "
                   "to arrange it."),
    ("Out for delivery", "Hi {first_name}, your order from {pharmacy} is out for delivery today."),
    ("Please call us", "Hi {first_name}, please call {pharmacy} at {phone}. Thank you."),
)

_GSM = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
           "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_GSM_EXTENDED = set("^{}\\[~]|€")    # these count as two


def first_name(given: str) -> str:
    words = (given or "").split()
    if not words:
        return ""
    return words[0].title() if words[0].isupper() else words[0]


def render(body: str, name: str, pharmacy: str, phone: str) -> str:
    """Fill the blanks. A blank with no value stays, so problem() stops the send."""
    if not name:
        body = body.replace(" {first_name}", "").replace("{first_name}", "")
    for blank, value in (("{first_name}", name), ("{pharmacy}", pharmacy), ("{phone}", phone)):
        if value:
            body = body.replace(blank, value)
    return body


def problem(body: str) -> str:
    """Why this message must not be sent, or ''."""
    if not body.strip():
        return "The message is empty."
    if len(body) > 1000:
        return "The message is longer than 1000 characters."
    if re.search(r"\{(first_name|pharmacy|phone)\}", body):
        return "The message still has blanks. Set the pharmacy name and phone in Settings."
    if re.search(r"[A-Z]{4}\d{10}", body.upper()):
        return "The message contains a scanned barcode. Remove it before sending."
    return ""


def sms_length(body: str) -> tuple[int, int]:
    """(characters used, number of texts)."""
    if all(c in _GSM or c in _GSM_EXTENDED for c in body):
        used = len(body) + sum(c in _GSM_EXTENDED for c in body)
        single, part = 160, 153
    else:
        used = len(body.encode("utf-16-le")) // 2
        single, part = 70, 67
    if not used:
        return 0, 0
    return used, 1 if used <= single else -(-used // part)
