"""WinRx patient lookup. This module only reads."""
from dataclasses import dataclass

from core.phone import to_e164
from core.scan import Scan
from db.connect import connect


@dataclass(frozen=True)
class Patient:
    phn: str
    surname: str = ""
    given: str = ""
    cell: str = ""      # +1XXXXXXXXXX, '' if WinRx has none that can be texted
    home: str = ""

    @property
    def name(self) -> str:
        return " ".join(part for part in (self.given, self.surname) if part)


def _text(value) -> str:
    if isinstance(value, float):        # numeric columns: 9000000890.0
        value = int(value)
    return str(value or "").strip()


def _patient(row: dict) -> Patient:
    area = _text(row.get("PAAREA"))
    return Patient(
        phn=_text(row.get("PANUM")),
        surname=_text(row.get("PASURNAME")),
        given=_text(row.get("PAGIVEN")),
        cell=to_e164(_text(row.get("PACELL")), area),
        home=(to_e164(_text(row.get("PAHOME")), area)
              or to_e164(_text(row.get("PAPHONE")), area)),
    )


class WinRxLookup:
    def __init__(self, config, connector=connect):
        self.config, self._connect = config, connector

    def _db(self):
        return self._connect(self.config, self.config.winrx_database)

    def ping(self) -> None:
        with self._db() as cn:
            cn.cursor().execute("SELECT TOP 1 PANUM FROM dbo.PATIENT")

    def find(self, scan: Scan) -> Patient | None:
        with self._db() as cn:
            cur = cn.cursor()
            phn = scan.phn
            if not phn:
                cur.execute("SELECT TOP 1 RXPANUM FROM dbo.RX WHERE RXNUM = ? AND RXBR = ?",
                            scan.rx, scan.branch)
                row = cur.fetchone()
                phn = _text(row[0]) if row else ""
                if not phn:
                    return None
            # WinRx pads PANUM
            cur.execute("SELECT TOP 1 * FROM dbo.PATIENT WHERE LTRIM(RTRIM(PANUM)) = ?", phn)
            row = cur.fetchone()
            if not row:
                return None
            names = [d[0].upper() for d in cur.description]
            return _patient(dict(zip(names, row)))
