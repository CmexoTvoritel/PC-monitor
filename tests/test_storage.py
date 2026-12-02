import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from pc_monitor import security
from pc_monitor.storage import Storage, from_utc_text, to_utc_text

T0 = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(security, "PBKDF2_ITERATIONS", 1000)   # быстрее в тестах
    s = Storage(tmp_path / "t.db", b"k" * 32)
    yield s
    s.close()


def test_schema_and_default_thresholds(st):
    assert st.thresholds() == {"cpu": 80.0, "ram": 85.0}
    tables = {r[0] for r in st.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"User", "Metric", "Measurement", "Event"} <= tables


def test_time_format_roundtrip():
    t = datetime(2026, 12, 2, 14, 5, 10, 503000, tzinfo=timezone.utc)
    assert to_utc_text(t) == "2026-12-02T14:05:10.503Z"
    assert from_utc_text(to_utc_text(t)) == t


def test_save_and_read(st):
    for i in range(3):
        st.save_measurement("cpu", T0 + timedelta(seconds=5 * i), 40 + i)
    st.save_measurement("ram", T0, 70.123)
    r = st.read_measurements(T0 - timedelta(minutes=1))
    assert r.damaged == 0
    assert [(c, v) for c, _, v in r.rows] == [("cpu", 40), ("ram", 70.12), ("cpu", 41), ("cpu", 42)]
    assert len(st.read_measurements(T0, code="ram").rows) == 1


def test_duplicate_measurement_ignored(st):
    assert st.save_measurement("cpu", T0, 50)
    assert not st.save_measurement("cpu", T0, 51)
    assert st.conn.execute("SELECT COUNT(*) FROM Measurement").fetchone()[0] == 1


def test_tampered_record_is_not_returned(st):
    st.save_measurement("cpu", T0, 95.0)
    st.save_measurement("cpu", T0 + timedelta(seconds=5), 96.0)
    # изменение значения в обход программы, напрямую через SQL
    st.conn.execute("UPDATE Measurement SET value = 45.0 WHERE measured_at_utc = ?", (to_utc_text(T0),))
    st.conn.commit()
    r = st.read_measurements(T0 - timedelta(seconds=1))
    assert r.damaged == 1 and [v for _, _, v in r.rows] == [96.0]
    assert st.verify_all() == (2, 1)


def test_wrong_key_detects_all(st, tmp_path):
    st.save_measurement("cpu", T0, 10)
    other = Storage(st.path, b"x" * 32)
    assert other.read_measurements(T0 - timedelta(seconds=1)).damaged == 1


def test_check_constraint_and_foreign_key(st):
    with pytest.raises(sqlite3.IntegrityError):
        st.conn.execute("INSERT INTO Measurement (metric_id, measured_at_utc, value, mac) "
                        "VALUES (1, 't', 150, x'00')")
    with pytest.raises(sqlite3.IntegrityError):
        st.conn.execute("INSERT INTO Measurement (metric_id, measured_at_utc, value, mac) "
                        "VALUES (99, 't', 50, x'00')")


def test_users_and_login(st):
    uid = st.add_user("admin", "password1")
    assert st.check_login("admin", "password1") == uid
    assert st.check_login("admin", "wrong") is None
    assert st.check_login("nobody", "password1") is None
    row = st.conn.execute("SELECT password_hash FROM User").fetchone()[0]
    assert "password1" not in row and row.startswith("pbkdf2_sha256$")
    with pytest.raises(sqlite3.IntegrityError):
        st.add_user("admin", "other123")


def test_thresholds_with_author(st):
    uid = st.add_user("admin", "password1")
    st.set_thresholds({"cpu": 70, "ram": 90}, uid)
    m = st.metrics()
    assert m["cpu"]["threshold"] == 70 and m["ram"]["updated_by"] == "admin"


def test_cleanup_older_than_7_days(st):
    now = T0 + timedelta(days=10)
    st.save_measurement("cpu", T0, 10)                           # 10 дней назад
    st.save_measurement("cpu", now - timedelta(days=1), 20)      # 1 день назад
    assert st.cleanup(7, now=now) == 1
    assert len(st.read_measurements(T0 - timedelta(days=1)).rows) == 1
