import re
from datetime import datetime, timedelta, timezone

import pytest

from pc_monitor import security
from pc_monitor.processing import Processed
from pc_monitor.recorder import Recorder
from pc_monitor.storage import Storage
from pc_monitor.web import create_app


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(security, "PBKDF2_ITERATIONS", 1000)
    st = Storage(tmp_path / "t.db", b"k" * 32)
    st.add_user("admin", "password1")
    rec = Recorder(st)
    now = datetime.now(timezone.utc)
    for i in range(12):
        ts = now - timedelta(seconds=5 * (12 - i))
        rec([Processed(ts, "cpu", 40.0 + i, True, 40.0 + i, True),
             Processed(ts, "ram", 70.0, True, 70.0, True)])
    app = create_app(st, rec, b"s" * 32)
    app.config["TESTING"] = True
    yield app.test_client(), st
    st.close()


def csrf(client, path):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def login(client, password="password1"):
    return client.post("/login", data={"login": "admin", "password": password,
                                        "csrf": csrf(client, "/login")})


def test_pages_require_login(env):
    c, _ = env
    for path in ["/", "/history", "/events", "/settings", "/api/current", "/history.csv"]:
        r = c.get(path)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_wrong_password(env):
    c, _ = env
    r = login(c, "bad")
    assert "Неверный логин или пароль" in r.get_data(as_text=True)


def test_login_and_pages(env):
    c, _ = env
    assert login(c).status_code == 302
    for path in ["/", "/history", "/events", "/settings"]:
        assert c.get(path).status_code == 200


def test_post_without_csrf_rejected(env):
    c, _ = env
    assert c.post("/login", data={"login": "admin", "password": "password1"}).status_code == 400


def test_api_current(env):
    c, _ = env
    login(c)
    d = c.get("/api/current").get_json()
    assert len(d["points"]) == 12 and d["thresholds"]["cpu"] == 80
    assert d["points"][-1]["cpu"]["smoothed"] == 51.0


def test_history_period_validation(env):
    c, _ = env
    login(c)
    assert c.get("/history?min=0").status_code == 400
    assert c.get("/history?min=2000").status_code == 400
    assert c.get("/history?min=abc").status_code == 400
    assert c.get("/history?min=60").status_code == 200


def test_history_hides_tampered(env):
    c, st = env
    login(c)
    st.conn.execute("UPDATE Measurement SET value = 1 WHERE measurement_id = 1")
    st.conn.commit()
    assert "неверным кодом HMAC: 1" in c.get("/history?min=60").get_data(as_text=True)


def test_csv_export(env):
    c, _ = env
    login(c)
    r = c.get("/history.csv?min=60")
    text = r.get_data(as_text=True)
    assert r.mimetype == "text/csv" and "attachment" in r.headers["Content-Disposition"]
    lines = text.lstrip("﻿").strip().splitlines()
    assert lines[0] == "Время (местное);Метрика;Значение, %" and len(lines) == 1 + 24        # 12 тактов × 2 метрики


def test_settings_validation_and_save(env):
    c, st = env
    login(c)
    token = csrf(c, "/settings")
    r = c.post("/settings", data={"cpu": "150", "ram": "85", "csrf": token})
    assert "Введите число от 1 до 100" in r.get_data(as_text=True)
    assert st.thresholds()["cpu"] == 80                      # ошибка ничего не меняет
    r = c.post("/settings", data={"cpu": "70,5", "ram": "90", "csrf": token}, follow_redirects=True)
    assert "Пороги сохранены" in r.get_data(as_text=True)
    assert st.metrics()["cpu"]["threshold"] == 70.5 and st.metrics()["cpu"]["updated_by"] == "admin"


def test_logout(env):
    c, _ = env
    login(c)
    c.post("/logout", data={"csrf": csrf(c, "/")})
    assert c.get("/").status_code == 302
