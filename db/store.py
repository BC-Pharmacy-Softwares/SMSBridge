"""What every PC shares, kept in SMSBridge's own database. MemoryStore is for tests and demo."""
import re
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from core.message import DEFAULT_TEMPLATES
from db.connect import connect

NOT_SENT = ("Failed", "SendingFailed", "DeliveryFailed")
OPEN = ("Queued", "Sent")           # a later delivery receipt may still arrive


@dataclass
class Template:
    id: int
    name: str
    body: str


@dataclass
class LogEntry:
    id: int
    created_at: datetime
    phn: str
    patient_name: str
    to_number: str
    body: str
    status: str
    rc_message_id: str = ""
    error: str = ""
    pc_name: str = ""
    win_user: str = ""


SCHEMA = (
    "IF OBJECT_ID('dbo.Settings') IS NULL CREATE TABLE dbo.Settings ("
    "Name nvarchar(50) NOT NULL PRIMARY KEY, Value nvarchar(4000) NOT NULL)",
    "IF OBJECT_ID('dbo.Templates') IS NULL CREATE TABLE dbo.Templates ("
    "Id int IDENTITY PRIMARY KEY, Name nvarchar(60) NOT NULL, Body nvarchar(1000) NOT NULL)",
    "IF OBJECT_ID('dbo.SmsLog') IS NULL CREATE TABLE dbo.SmsLog ("
    "Id int IDENTITY PRIMARY KEY, CreatedAt datetime NOT NULL DEFAULT GETDATE(), "
    "Phn varchar(13) NOT NULL DEFAULT '', PatientName nvarchar(100) NOT NULL DEFAULT '', "
    "ToNumber varchar(20) NOT NULL, Body nvarchar(1000) NOT NULL, Status varchar(20) NOT NULL, "
    "RcMessageId varchar(40) NOT NULL DEFAULT '', Error nvarchar(200) NOT NULL DEFAULT '', "
    "PcName nvarchar(64) NOT NULL DEFAULT '', WinUser nvarchar(64) NOT NULL DEFAULT '')",
    "IF OBJECT_ID('dbo.DoNotText') IS NULL CREATE TABLE dbo.DoNotText ("
    "Phone varchar(20) NOT NULL PRIMARY KEY, Phn varchar(13) NOT NULL DEFAULT '', "
    "AddedAt datetime NOT NULL DEFAULT GETDATE(), AddedBy nvarchar(64) NOT NULL DEFAULT '')",
)


NOT_READY = ("The shared database is not ready. On the first PC, click Set up shared database. "
             "On other PCs, give this SQL login access to it.")


def store_name(config) -> str:
    """SMSBridge's database name. We write to it, so never blank and never WinRx's."""
    name = config.store_database.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError("The database name may only contain letters, numbers and _")
    if name.lower() == config.winrx_database.strip().lower():
        raise ValueError("SMSBridge needs its own database, not the WinRx one")
    return name


def ensure_schema(config, connector=connect) -> None:
    """Create the SMSBridge database, its tables and the default templates."""
    name = store_name(config)
    with connector(config, "master", autocommit=True) as cn:
        cn.cursor().execute(f"IF DB_ID(N'{name}') IS NULL CREATE DATABASE [{name}]")
    with connector(config, name) as cn:
        cur = cn.cursor()
        for statement in SCHEMA:
            cur.execute(statement)
        cur.execute("SELECT COUNT(*) FROM dbo.Templates")
        if cur.fetchone()[0] == 0:
            for title, body in DEFAULT_TEMPLATES:
                cur.execute("INSERT INTO dbo.Templates (Name, Body) VALUES (?, ?)", title, body)


def _entry(row: dict) -> LogEntry:
    return LogEntry(row["Id"], row["CreatedAt"], row["Phn"], row["PatientName"], row["ToNumber"],
                    row["Body"], row["Status"], row["RcMessageId"], row["Error"], row["PcName"],
                    row["WinUser"])


class SqlStore:
    def __init__(self, config, connector=connect):
        self.config = config        # read on every call, so Settings changes apply at once
        self._connect = connector

    @contextmanager
    def _db(self):
        try:
            with self._connect(self.config, store_name(self.config)) as cn:
                yield cn
        except Exception as e:     # 4060: can't open the database, 208: its tables are missing
            if "(4060)" in str(e) or ("(208)" in str(e) and "dbo." in str(e)):
                raise RuntimeError(NOT_READY) from e
            raise

    def _rows(self, sql: str, *params) -> list[dict]:
        with self._db() as cn:
            cur = cn.cursor()
            cur.execute(sql, *params)
            if cur.description is None:
                return []
            names = [d[0] for d in cur.description]
            return [dict(zip(names, row)) for row in cur.fetchall()]

    def settings(self) -> dict:
        return {r["Name"]: r["Value"] for r in self._rows("SELECT Name, Value FROM dbo.Settings")}

    def save_settings(self, values: dict) -> None:
        with self._db() as cn:
            cur = cn.cursor()
            for name, value in values.items():
                cur.execute("DELETE FROM dbo.Settings WHERE Name = ?", name)
                cur.execute("INSERT INTO dbo.Settings (Name, Value) VALUES (?, ?)", name, value)

    def templates(self) -> list[Template]:
        return [Template(r["Id"], r["Name"], r["Body"])
                for r in self._rows("SELECT Id, Name, Body FROM dbo.Templates ORDER BY Id")]

    def save_template(self, template: Template) -> int:
        if template.id:
            self._rows("UPDATE dbo.Templates SET Name = ?, Body = ? WHERE Id = ?",
                       template.name, template.body, template.id)
            return template.id
        return self._rows("INSERT INTO dbo.Templates (Name, Body) OUTPUT INSERTED.Id "
                          "VALUES (?, ?)", template.name, template.body)[0]["Id"]

    def delete_template(self, template_id: int) -> None:
        self._rows("DELETE FROM dbo.Templates WHERE Id = ?", template_id)

    def add_log(self, phn, patient_name, to_number, body, pc_name, win_user) -> int:
        return self._rows(
            "INSERT INTO dbo.SmsLog (Phn, PatientName, ToNumber, Body, Status, PcName, WinUser) "
            "OUTPUT INSERTED.Id VALUES (?, ?, ?, ?, 'Sending', ?, ?)",
            phn[:13], patient_name[:100], to_number, body, pc_name[:64], win_user[:64])[0]["Id"]

    def update_log(self, log_id, status, rc_message_id="", error="") -> None:
        sets, params = "Status = ?, Error = ?", [status, error[:200]]
        if rc_message_id:
            sets, params = sets + ", RcMessageId = ?", params + [rc_message_id]
        self._rows(f"UPDATE dbo.SmsLog SET {sets} WHERE Id = ?", *params, log_id)

    def history(self, limit: int = 200) -> list[LogEntry]:
        return [_entry(r) for r in
                self._rows(f"SELECT TOP {int(limit)} * FROM dbo.SmsLog ORDER BY Id DESC")]

    def recent_duplicate(self, to_number: str, body: str) -> LogEntry | None:
        rows = self._rows(
            "SELECT TOP 1 * FROM dbo.SmsLog WHERE ToNumber = ? AND Body = ? "
            "AND Status NOT IN ('Failed', 'SendingFailed', 'DeliveryFailed') "
            "AND CreatedAt >= DATEADD(hour, -24, GETDATE()) ORDER BY Id DESC", to_number, body)
        return _entry(rows[0]) if rows else None

    def open_messages(self, pc_name: str) -> list[LogEntry]:
        return [_entry(r) for r in self._rows(
            "SELECT TOP 5 * FROM dbo.SmsLog WHERE PcName = ? AND Status IN ('Queued', 'Sent') "
            "AND RcMessageId <> '' AND CreatedAt >= DATEADD(minute, -10, GETDATE()) "
            "ORDER BY Id DESC", pc_name[:64])]

    def is_blocked(self, number: str) -> bool:
        return bool(self._rows("SELECT Phone FROM dbo.DoNotText WHERE Phone = ?", number))

    def set_blocked(self, number, blocked, phn="", by="") -> None:
        with self._db() as cn:
            cur = cn.cursor()
            cur.execute("DELETE FROM dbo.DoNotText WHERE Phone = ?", number)
            if blocked:
                cur.execute("INSERT INTO dbo.DoNotText (Phone, Phn, AddedBy) VALUES (?, ?, ?)",
                            number, phn[:13], by[:64])


class MemoryStore:
    def __init__(self, now=datetime.now):
        self._now = now
        self._settings: dict = {}
        self._templates = [Template(i, n, b) for i, (n, b) in enumerate(DEFAULT_TEMPLATES, 1)]
        self._log: list[LogEntry] = []
        self._blocked: set[str] = set()

    def settings(self):
        return dict(self._settings)

    def save_settings(self, values):
        self._settings.update(values)

    def templates(self):
        return [replace(t) for t in self._templates]

    def save_template(self, template):
        if template.id:
            self._templates = [replace(template) if t.id == template.id else t
                               for t in self._templates]
            return template.id
        new_id = max((t.id for t in self._templates), default=0) + 1
        self._templates.append(replace(template, id=new_id))
        return new_id

    def delete_template(self, template_id):
        self._templates = [t for t in self._templates if t.id != template_id]

    def add_log(self, phn, patient_name, to_number, body, pc_name, win_user):
        entry = LogEntry(len(self._log) + 1, self._now(), phn, patient_name, to_number, body,
                         "Sending", pc_name=pc_name, win_user=win_user)
        self._log.append(entry)
        return entry.id

    def update_log(self, log_id, status, rc_message_id="", error=""):
        entry = self._log[log_id - 1]
        entry.status, entry.error = status, error[:200]
        entry.rc_message_id = rc_message_id or entry.rc_message_id

    def history(self, limit=200):
        return [replace(e) for e in reversed(self._log)][:limit]

    def recent_duplicate(self, to_number, body):
        since = self._now() - timedelta(hours=24)
        return next((e for e in self.history() if e.to_number == to_number and e.body == body
                     and e.status not in NOT_SENT and e.created_at >= since), None)

    def open_messages(self, pc_name):
        since = self._now() - timedelta(minutes=10)
        return [e for e in self.history() if e.pc_name == pc_name and e.status in OPEN
                and e.rc_message_id and e.created_at >= since][:5]

    def is_blocked(self, number):
        return number in self._blocked

    def set_blocked(self, number, blocked, phn="", by=""):
        self._blocked.add(number) if blocked else self._blocked.discard(number)
