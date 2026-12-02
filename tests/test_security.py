import json

from pc_monitor import security


def test_password_hash_and_verify():
    h = security.hash_password("секретный пароль", iterations=1000)
    assert h.startswith("pbkdf2_sha256$1000$")
    assert security.verify_password("секретный пароль", h)
    assert not security.verify_password("другой пароль", h)


def test_same_password_gives_different_hashes():
    # соль случайная, поэтому одинаковые пароли хранятся по-разному
    assert security.hash_password("qwerty", 1000) != security.hash_password("qwerty", 1000)


def test_password_not_stored_in_plain_text():
    assert "qwerty" not in security.hash_password("qwerty", 1000)


def test_broken_hash_string_rejected():
    assert not security.verify_password("x", "not-a-hash")


def test_mac_detects_value_change():
    key = b"k" * 32
    mac = security.compute_mac(key, 1, "2026-12-02T10:00:05.000Z", 45.0)
    assert security.verify_mac(key, 1, "2026-12-02T10:00:05.000Z", 45.0, mac)
    assert not security.verify_mac(key, 1, "2026-12-02T10:00:05.000Z", 95.0, mac)
    assert not security.verify_mac(key, 2, "2026-12-02T10:00:05.000Z", 45.0, mac)
    assert not security.verify_mac(key, 1, "2026-12-02T10:00:10.000Z", 45.0, mac)


def test_mac_depends_on_key():
    m1 = security.compute_mac(b"a" * 32, 1, "t", 1.0)
    m2 = security.compute_mac(b"b" * 32, 1, "t", 1.0)
    assert m1 != m2 and len(m1) == 32


def test_keys_file_created_once(tmp_path):
    path = tmp_path / "keys.json"
    k1 = security.load_or_create_keys(path)
    k2 = security.load_or_create_keys(path)
    assert k1 == k2 and len(k1["hmac_key"]) == 32
    assert set(json.loads(path.read_text())) == {"hmac_key", "session_secret"}
