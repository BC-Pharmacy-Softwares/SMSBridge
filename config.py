"""Settings kept on this PC only: how to reach SQL Server. Everything else is shared in SQL."""
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "SMSBridge"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class Config:
    sql_server: str = r"localhost\SQLEXPRESS"
    winrx_database: str = "winrxdata"
    store_database: str = "SMSBridge"
    sql_username: str = ""      # blank = Windows Authentication
    sql_password: str = ""
    replies_seen: str = ""      # newest reply this PC has dismissed (local time)
    settings_lock: str = ""     # last known hash of the settings password

    @classmethod
    def load(cls, path: Path = CONFIG_FILE) -> "Config":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            config = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            config.fill_blanks()
            return config
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def fill_blanks(self) -> None:
        """A blank database name means the usual one, never whatever the SQL login defaults to."""
        for name in ("winrx_database", "store_database"):
            if not str(getattr(self, name)).strip():
                setattr(self, name, getattr(type(self), name))

    def save(self, path: Path = CONFIG_FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
