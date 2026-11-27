from pc_monitor.device import build_frame, quantize
from pc_monitor.link import Channel, Receiver


def frame(seq, cpu=50.0, ram=60.0):
    return build_frame(seq, seq * 1000, quantize(cpu), quantize(ram))


def test_good_frame_decoded():
    v = Receiver().parse(frame(0, 42.0, 77.0))
    assert abs(v["cpu"] - 42.0) < 0.02 and abs(v["ram"] - 77.0) < 0.02


def test_any_single_bit_error_is_detected():
    good = frame(5)
    for bit in range(len(good) * 8):
        bad = bytearray(good)
        bad[bit // 8] ^= 1 << (bit % 8)
        r = Receiver()
        assert r.parse(bytes(bad)) is None
        assert r.stats.crc_errors + r.stats.bad_frames == 1


def test_lost_frames_counted_by_sequence():
    r = Receiver()
    for seq in [0, 1, 4, 5]:          # кадры 2 и 3 потеряны
        r.parse(frame(seq))
    assert r.stats.lost == 2 and r.stats.ok == 4


def test_sequence_wraparound_is_not_loss():
    r = Receiver()
    r.parse(frame(65535))
    r.parse(frame(0))
    assert r.stats.lost == 0


def test_wrong_length_rejected():
    r = Receiver()
    assert r.parse(frame(0)[:-1]) is None and r.stats.bad_frames == 1


def test_channel_statistics():
    ch = Channel(loss=0.1, corrupt=0.1, seed=3)
    out = [ch.transmit(frame(i)) for i in range(2000)]
    lost = sum(o is None for o in out)
    assert 120 < lost < 280            # около 10 %


def test_corrupted_frame_not_counted_as_lost():
    r = Receiver()
    r.parse(frame(0))
    bad = bytearray(frame(1)); bad[6] ^= 0x10
    r.parse(bytes(bad))                # кадр 1 пришёл искажённым
    r.parse(frame(2))
    assert r.stats.crc_errors == 1 and r.stats.lost == 0


def test_channel_and_receiver_counts_add_up():
    ch, r = Channel(loss=0.05, corrupt=0.05, seed=11), Receiver()
    for i in range(1000):
        r.parse(ch.transmit(frame(i % 65536)))
    st = r.stats
    total = st.ok + st.crc_errors + st.bad_frames + st.lost
    assert 990 <= total <= 1000        # кадры, потерянные в самом конце, ещё не обнаружены
