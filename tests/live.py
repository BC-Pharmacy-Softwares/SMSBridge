"""Settings for tests against a real SQL Server. They only touch *_test databases."""
import os

from config import Config

SERVER = os.environ.get("SMSBRIDGE_TEST_SQL", "")


def config() -> Config:
    return Config(sql_server=SERVER,
                  sql_username=os.environ.get("SMSBRIDGE_TEST_USER", ""),
                  sql_password=os.environ.get("SMSBRIDGE_TEST_PASSWORD", ""),
                  store_database="SMSBridge_test",
                  winrx_database="winrx_test")
