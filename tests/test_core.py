import pytest

from core.message import first_name, problem, render, sms_length
from core.phone import pretty, to_e164
from core.scan import Scan, parse_scan


@pytest.mark.parametrize("text, expected", [
    ("RCPT9000000890", Scan(phn="9000000890")),
    ("rcpt9000000890\r", Scan(phn="9000000890")),
    ("FP-RCPT9000000890", Scan(phn="9000000890")),
    ("RCPT9000000890 - JANE SAMPLE 01-Jan-2010", Scan(phn="9000000890")),
    ("9000 000 890", Scan(phn="9000000890")),
    ("R60004A", Scan(rx=60004, branch="A")),
])
def test_scans(text, expected):
    assert parse_scan(text) == expected


@pytest.mark.parametrize("text", ["", "HELLO", "12345", "R0A", "RCPT60004A", "062800000000"])
def test_other_barcodes_are_refused(text):
    with pytest.raises(ValueError):
        parse_scan(text)


@pytest.mark.parametrize("number, area, expected", [
    ("604-555-0142", "", "+16045550142"),
    ("(604) 555 0142", "250", "+16045550142"),
    ("1 604 555 0142", "", "+16045550142"),
    ("555-0142", "604", "+16045550142"),
    ("555-0142", "", ""),
    ("000-000-0000", "", ""),
    ("", "604", ""),
    (None, None, ""),
])
def test_phone_numbers(number, area, expected):
    assert to_e164(number, area) == expected


def test_pretty_number():
    assert pretty("+16045550142") == "(604) 555-0142"


def test_names_from_winrx_are_tidied():
    assert first_name("JANE MARIE") == "Jane"
    assert first_name("MARY-ANN") == "Mary-Ann"
    assert first_name("McKay") == "McKay"
    assert first_name("  ") == ""


def test_templates_are_filled():
    body = "Hi {first_name}, call {pharmacy} at {phone}."
    assert render(body, "Jane", "Demo Pharmacy", "604-555-0100") == \
        "Hi Jane, call Demo Pharmacy at 604-555-0100."
    assert render(body, "", "Demo Pharmacy", "604-555-0100").startswith("Hi, call")


def test_messages_that_must_not_be_sent():
    assert problem("   ")
    assert problem("x" * 1001)
    assert problem(render("Call {pharmacy}", "", "", ""))
    assert problem("Ready RCPT9000000890")
    assert problem("Ready at 6045550142") == ""


@pytest.mark.parametrize("body, expected", [
    ("", (0, 0)),
    ("a" * 160, (160, 1)),
    ("a" * 161, (161, 2)),
    ("€", (2, 1)),
    ("ê" * 71, (71, 2)),
])
def test_sms_length(body, expected):
    assert sms_length(body) == expected
