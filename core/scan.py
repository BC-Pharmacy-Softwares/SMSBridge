"""Turn what the scanner typed into a patient reference."""
import re
from dataclasses import dataclass

# WinRx patient document: four letters + PHN, e.g. RCPT9000000890
_DOCUMENT = re.compile(r"^(?:FP-|LP-)?[A-Z]{4}(\d{1,13})\b")
# WinRx prescription: R + Rx number + location letter, e.g. R60004A
_PRESCRIPTION = re.compile(r"^R(\d{1,15})([A-Z])$")


@dataclass(frozen=True)
class Scan:
    phn: str = ""
    rx: int = 0
    branch: str = ""


def parse_scan(text: str) -> Scan:
    value = text.strip().upper()
    match = _DOCUMENT.match(value)
    if match:
        return Scan(phn=match.group(1))
    match = _PRESCRIPTION.match(value)
    if match and int(match.group(1)):
        return Scan(rx=int(match.group(1)), branch=match.group(2))
    typed = value.replace(" ", "")
    if re.fullmatch(r"\d{10}", typed):
        return Scan(phn=typed)
    raise ValueError("Not a WinRx receipt or prescription barcode, or a 10-digit PHN")
