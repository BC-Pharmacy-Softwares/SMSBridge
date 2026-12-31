"""SQL Server connection (same driver rules as FaxBridge)."""
from contextlib import contextmanager

try:
    import pyodbc
except ImportError:        # tests and demo mode run without it
    pyodbc = None

_DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
            "ODBC Driver 13 for SQL Server", "SQL Server Native Client 11.0", "SQL Server")


def _pick_driver() -> str:
    installed = set(pyodbc.drivers())
    for name in _DRIVERS:
        if name in installed:
            return name
    raise RuntimeError("No SQL Server ODBC driver installed. "
                       "Install 'ODBC Driver 18 for SQL Server' from Microsoft.")


def _connection_string(config, database: str) -> str:
    driver = _pick_driver()
    text = f"DRIVER={{{driver}}};SERVER={config.sql_server};DATABASE={database};"
    if driver.startswith("ODBC Driver 18"):    # SQL Express has a self-signed certificate
        text += "Encrypt=yes;TrustServerCertificate=yes;"
    user = config.sql_username.strip()
    if user:
        password = config.sql_password.replace("}", "}}")
        return text + f"UID={user};PWD={{{password}}};"
    return text + "Trusted_Connection=yes;"


@contextmanager
def connect(config, database: str, autocommit: bool = False):
    """Commit on success, roll back on error, always close."""
    if pyodbc is None:
        raise RuntimeError("pyodbc is not installed")
    cn = pyodbc.connect(_connection_string(config, database), timeout=5, autocommit=autocommit)
    try:
        yield cn
        if not autocommit:
            cn.commit()
    finally:
        cn.close()
