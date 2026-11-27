import threading

from pc_monitor.acquisition import Acquisition
from pc_monitor.config import Settings
from pc_monitor.model import LoadModel
from pc_monitor.ring_buffer import RingBuffer


def test_model_is_reproducible():
    a, b = LoadModel(seed=5), LoadModel(seed=5)
    assert [a.step()[2]["cpu"] for _ in range(50)] == [b.step()[2]["cpu"] for _ in range(50)]


def test_model_values_in_range():
    m = LoadModel()
    for _ in range(500):
        _, _, v = m.step()
        assert 0 <= v["cpu"] <= 100 and 0 <= v["ram"] <= 100


def test_buffer_stats():
    b = RingBuffer(10)
    for v in [10, 20, 30, 40]:
        b.append(v)
    s = b.stats(3)
    assert s == {"min": 20, "max": 40, "mean": 30, "count": 3}


def test_buffer_concurrent_writers():
    b = RingBuffer(100000)
    def writer():
        for i in range(10000):
            b.append(i)
    ts = [threading.Thread(target=writer) for _ in range(4)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert len(b) == 40000


def test_acquisition_thread_runs_and_stops():
    got = []
    acq = Acquisition(LoadModel(period_s=0.01), Settings(period_s=0.01), sinks=[got.append], count=30)
    acq.start()
    acq.join(5)
    assert not acq.is_alive() and acq.error is None
    assert len(got) == 30 and acq.sampler.missed == 0
