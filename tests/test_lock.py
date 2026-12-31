from core.lock import check_password, hash_password


def test_only_the_right_password_passes():
    stored = hash_password("front-desk-9")
    assert "front-desk-9" not in stored
    assert check_password("front-desk-9", stored)
    assert not check_password("front-desk-8", stored)
    assert hash_password("front-desk-9") != stored      # salted


def test_a_missing_or_damaged_value_never_passes():
    assert not check_password("", "")
    assert not check_password("x", "not-a-hash")
