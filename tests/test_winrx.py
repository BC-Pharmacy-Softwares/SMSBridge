from contextlib import contextmanager

import pytest

from config import Config
from core.scan import Scan
from db.connect import connect
from db.winrx import WinRxLookup
from tests import live

COLUMNS = ["PANUM", "PASURNAME", "PAGIVEN", "PACELL", "PAHOME", "PAAREA"]
ROW = ["9000000890   ", "SAMPLE ", "JANE ", "555-0142", "604-555-0199", "604"]


class FakeCursor:
    def __init__(self, sql_seen, results):
        self.sql_seen, self.results, self.row = sql_seen, results, None
        self.description = [(c,) for c in COLUMNS]

    def execute(self, sql, *params):
        self.sql_seen.append(sql)
        self.row = self.results.pop(0)

    def fetchone(self):
        return self.row


def lookup(*results):
    seen, queue = [], list(results)

    class Connection:
        def cursor(self):
            return FakeCursor(seen, queue)

    @contextmanager
    def connector(config, database, autocommit=False):
        assert database == "winrxdata"
        yield Connection()

    return WinRxLookup(Config(), connector), seen


def test_patient_and_numbers_from_a_receipt():
    winrx, seen = lookup(ROW)
    patient = winrx.find(Scan(phn="9000000890"))
    assert (patient.phn, patient.name) == ("9000000890", "JANE SAMPLE")
    assert (patient.cell, patient.home) == ("+16045550142", "+16045550199")


def test_a_prescription_barcode_goes_through_the_rx_table():
    winrx, seen = lookup((9000000890.0,), ROW)
    assert winrx.find(Scan(rx=60004, branch="A")).phn == "9000000890"
    assert "dbo.RX" in seen[0] and "dbo.PATIENT" in seen[1]


def test_unknown_patient_or_rx():
    assert lookup(None)[0].find(Scan(phn="9000000001")) is None
    assert lookup(None)[0].find(Scan(rx=1, branch="A")) is None


def test_winrx_is_only_read():
    winrx, seen = lookup((9000000890.0,), ROW, ["9000000890"])
    winrx.find(Scan(rx=60004, branch="A"))
    winrx.ping()
    assert seen and all(sql.startswith("SELECT ") for sql in seen)


@pytest.mark.skipif(not live.SERVER, reason="set SMSBRIDGE_TEST_SQL")
def test_lookup_against_sql_server():
    config = live.config()
    with connect(config, "master", autocommit=True) as cn:
        cn.cursor().execute("IF DB_ID('winrx_test') IS NULL CREATE DATABASE winrx_test")
    with connect(config, "winrx_test") as cn:
        cur = cn.cursor()
        cur.execute("IF OBJECT_ID('dbo.PATIENT') IS NULL CREATE TABLE dbo.PATIENT (PANUM char(13), "
                    "PASURNAME varchar(50), PAGIVEN varchar(50), PACELL varchar(20), "
                    "PAHOME varchar(20), PAPHONE varchar(20), PAAREA varchar(3))")
        cur.execute("IF OBJECT_ID('dbo.RX') IS NULL CREATE TABLE dbo.RX "
                    "(RXNUM float, RXBR varchar(2), RXPANUM char(13))")
        cur.execute("DELETE FROM dbo.PATIENT")
        cur.execute("DELETE FROM dbo.RX")
        cur.execute("INSERT INTO dbo.PATIENT VALUES "
                    "('9000000890', 'SAMPLE', 'JANE', '555-0142', '', '', '604')")
        cur.execute("INSERT INTO dbo.RX VALUES (60004, 'A', '9000000890')")
    winrx = WinRxLookup(config)
    winrx.ping()
    assert winrx.find(Scan(rx=60004, branch="A")).cell == "+16045550142"
    assert winrx.find(Scan(phn="9000000890")).name == "JANE SAMPLE"
