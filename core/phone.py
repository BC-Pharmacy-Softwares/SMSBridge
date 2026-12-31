"""North American phone numbers as WinRx stores them."""


def to_e164(number: str, area: str = "") -> str:
    """'604-555-0142' → '+16045550142'. A 7-digit number takes the area code. '' if unusable."""
    digits = "".join(c for c in str(number or "") if c.isdigit())
    area_digits = "".join(c for c in str(area or "") if c.isdigit())
    if len(digits) == 7 and len(area_digits) == 3:
        digits = area_digits + digits
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        return ""
    return "+1" + digits


def pretty(e164: str) -> str:
    if len(e164) == 12 and e164.startswith("+1"):
        return f"({e164[2:5]}) {e164[5:8]}-{e164[8:]}"
    return e164
