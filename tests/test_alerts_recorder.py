from datetime import datetime, timedelta, timezone

import pytest

from pc_monitor import security
from pc_monitor.alerts import ThresholdMonitor
from pc_monitor.processing import Processed
from pc_monitor.recorder import Recorder
from pc_monitor.storage import Storage

T0 = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(security, "PBKDF2_ITERATIONS", 1000)
    s = Storage(tmp_path / "t.db", b"k" * 32)
    yield s
    s.close()


def test_one_exceed_one_event(st):
    mon = ThresholdMonitor(st)                     # порог CPU 80 %
    seq = [50, 85, 92, 88, 70, 60, 90]
    res = [mon.check("cpu", T0 + timedelta(seconds=5 * i), v) for i, v in enumerate(seq)]
    assert res == [None, "opened", "continued", "continued", "closed", None, "opened"]
    ev = st.list_events()
    assert len(ev) == 2
    first = ev[1]
    assert first["max_value"] == 92 and first["ended_at_utc"] is not None
    assert ev[0]["ended_at_utc"] is None                      # второе превышение продолжается
    assert [a["code"] for a in st.active_events()] == ["cpu"]


def test_equal_to_threshold_closes(st):
    mon = ThresholdMonitor(st)
    mon.check("cpu", T0, 81)
    assert mon.check("cpu", T0 + timedelta(seconds=5), 80) == "closed"


def results(ts, cpu, ram, stored):
    return [Processed(ts, "cpu", cpu, True, cpu, stored), Processed(ts, "ram", ram, True, ram, stored)]


def test_recorder_saves_only_marked_values(st):
    rec = Recorder(st)
    for i in range(10):
        rec(results(T0 + timedelta(seconds=i), 30.0 + i, 70.0, stored=(i % 5 == 4)))
    assert rec.saved == 4                                     # 2 такта записи × 2 метрики
    assert len(rec.snapshot()) == 10
    r = st.read_measurements(T0 - timedelta(seconds=1))
    assert [round(v, 1) for c, _, v in r.rows if c == "cpu"] == [34.0, 39.0]


def test_recorder_opens_event_on_high_value(st):
    rec = Recorder(st)
    rec(results(T0, 95.0, 70.0, stored=True))
    assert [a["code"] for a in st.active_events()] == ["cpu"]


def test_recorder_runs_cleanup_hourly(st):
    t = [0.0]
    rec = Recorder(st, clock=lambda: t[0])
    st.save_measurement("cpu", T0 - timedelta(days=30), 10)
    rec(results(T0, 10.0, 10.0, stored=False))                # первый вызов — очистка
    assert st.verify_all()[0] == 0
    st.save_measurement("cpu", T0 - timedelta(days=30), 10)
    t[0] = 1800
    rec(results(T0, 10.0, 10.0, stored=False))                # прошло полчаса — не чистит
    assert st.verify_all()[0] == 1
    t[0] = 3600
    rec(results(T0, 10.0, 10.0, stored=False))                # прошёл час — чистит
    assert st.verify_all()[0] == 0
