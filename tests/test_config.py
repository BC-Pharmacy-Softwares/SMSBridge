from config import Config


def test_settings_survive_a_round_trip(tmp_path):
    path = tmp_path / "config.json"
    Config(sql_server=r"SERVER\SQLEXPRESS", sql_username="sms").save(path)
    loaded = Config.load(path)
    assert loaded.sql_server == r"SERVER\SQLEXPRESS"
    assert loaded.sql_username == "sms"
    assert loaded.store_database == "SMSBridge"


def test_a_damaged_file_gives_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    assert Config.load(path) == Config()


def test_blank_database_names_fall_back_to_the_usual_ones(tmp_path):
    path = tmp_path / "config.json"
    Config(winrx_database="", store_database="  ").save(path)
    loaded = Config.load(path)
    assert (loaded.winrx_database, loaded.store_database) == ("winrxdata", "SMSBridge")
