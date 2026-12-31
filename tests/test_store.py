from datetime import datetime, timedelta

import pytest

from config import Config
from db.connect import connect
from db.store import MemoryStore, SqlStore, Template, ensure_schema
from tests import live

NUMBER = "+16045550142"


@pytest.fixture(params=["memory", "sql"])
def store(request):
    if request.param == "memory":
        return MemoryStore()
    if not live.SERVER:
        pytest.skip("set SMSBRIDGE_TEST_SQL to test against SQL Server")
    config = live.config()
    ensure_schema(config)
    with connect(config, config.store_database) as cn:
        for table in ("Settings", "Templates", "SmsLog", "DoNotText"):
            cn.cursor().execute(f"DELETE FROM dbo.{table}")
    ensure_schema(config)     # puts the default templates back
    return SqlStore(config)


def add(store, body="Hello", pc="PC1"):
    return store.add_log("9000000890", "JANE SAMPLE", NUMBER, body, pc, "staff")


def test_settings_are_saved_and_replaced(store):
    store.save_settings({"pharmacy_name": "One", "rc_jwt": "j" * 2000})
    store.save_settings({"pharmacy_name": "Two"})
    assert store.settings() == {"pharmacy_name": "Two", "rc_jwt": "j" * 2000}


def test_templates_start_with_defaults_and_can_change(store):
    assert [t.name for t in store.templates()][0] == "Ready for pickup"
    new_id = store.save_template(Template(0, "Flu shots", "Flu shots are in."))
    store.save_template(Template(new_id, "Flu shots", "Flu shots are here."))
    assert [t.body for t in store.templates() if t.id == new_id] == ["Flu shots are here."]
    store.delete_template(new_id)
    assert all(t.id != new_id for t in store.templates())


def test_history_is_newest_first_and_updates(store):
    first = add(store, "first")
    second = add(store, "second")
    store.update_log(second, "Queued", "555")
    store.update_log(second, "Delivered")
    rows = store.history()
    assert [r.id for r in rows] == [second, first]
    assert (rows[0].status, rows[0].rc_message_id) == ("Delivered", "555")
    assert rows[1].status == "Sending"
    assert isinstance(rows[0].created_at, datetime)


def test_duplicates_count_unless_the_first_failed(store):
    log_id = add(store)
    assert store.recent_duplicate(NUMBER, "Hello").id == log_id
    assert store.recent_duplicate(NUMBER, "Other") is None
    store.update_log(log_id, "Failed", error="refused")
    assert store.recent_duplicate(NUMBER, "Hello") is None


def test_only_this_pcs_unfinished_texts_are_checked(store):
    mine, done, theirs = add(store), add(store), add(store, pc="PC2")
    store.update_log(mine, "Queued", "1")
    store.update_log(done, "Delivered", "2")
    store.update_log(theirs, "Queued", "3")
    assert [r.id for r in store.open_messages("PC1")] == [mine]


def test_do_not_text(store):
    store.set_blocked(NUMBER, True, "9000000890", "staff")
    store.set_blocked(NUMBER, True)
    assert store.is_blocked(NUMBER)
    store.set_blocked(NUMBER, False)
    assert not store.is_blocked(NUMBER)


def test_a_day_old_text_is_not_a_duplicate():
    clock = [datetime(2026, 1, 1, 9, 0)]
    store = MemoryStore(now=lambda: clock[0])
    add(store)
    clock[0] += timedelta(hours=25)
    assert store.recent_duplicate(NUMBER, "Hello") is None


@pytest.mark.parametrize("name", ["winrxdata", "WinRxData", "bad]name"])
def test_setup_refuses_the_winrx_database_and_odd_names(name):
    def never(*args, **kwargs):
        raise AssertionError("must not connect")
    with pytest.raises(ValueError):
        ensure_schema(Config(store_database=name), connector=never)


@pytest.mark.parametrize("name", ["", "winrxdata"])
def test_shared_data_never_goes_to_the_default_or_winrx_database(name):
    def never(*args, **kwargs):
        raise AssertionError("must not connect")
    with pytest.raises(ValueError):
        SqlStore(Config(store_database=name), connector=never).save_settings({"a": "b"})


@pytest.mark.parametrize("error", [
    'Cannot open database "SMSBridge" requested by the login. The login failed. (4060)',
    "Invalid object name 'dbo.Settings'. (208)",
])
def test_a_database_that_is_not_set_up_says_what_to_do(error):
    def broken(*args, **kwargs):
        raise Exception("42000", f"[Microsoft][SQL Server]{error}")
    with pytest.raises(RuntimeError, match="Set up shared database"):
        SqlStore(Config(), connector=broken).settings()


@pytest.mark.skipif(not live.SERVER, reason="set SMSBRIDGE_TEST_SQL")
@pytest.mark.parametrize("name", ["SMSBridge_missing_test", "master"])
def test_real_sql_server_errors_for_an_unready_database_are_recognised(name):
    config = live.config()
    config.store_database = name
    with pytest.raises(RuntimeError, match="Set up shared database"):
        SqlStore(config).settings()
