import pytest
from pc_monitor.filters import ExponentialMovingAverage, moving_average


def test_sma():
    assert moving_average([10, 20, 30, 40, 50]) == 30


def test_sma_spike_is_damped():
    # одиночный выброс 100 % на фоне 10 % после сглаживания по 5 даёт всего 28 %
    assert moving_average([10, 10, 100, 10, 10]) == 28


def test_sma_empty():
    with pytest.raises(ValueError):
        moving_average([])


def test_ema():
    e = ExponentialMovingAverage(5)          # alpha = 1/3
    assert e.update(30) == 30
    assert e.update(60) == pytest.approx(40)


from pc_monitor.filters import FIRFilter, Median, SMA, WMA, make_filter


def test_sma_is_fir_with_equal_coeffs():
    assert SMA(5).step([10, 20, 30, 40, 50]) == pytest.approx(moving_average([10, 20, 30, 40, 50]))


def test_fir_general_formula():
    # Yn = 0.5·X(n) + 0.3·X(n−1) + 0.2·X(n−2)
    f = FIRFilter([0.5, 0.3, 0.2])
    assert f.step([10, 20, 30]) == pytest.approx(0.5 * 30 + 0.3 * 20 + 0.2 * 10)


def test_wma_weights_newest_most():
    # веса 5,4,3,2,1 из 15: новое значение 100 даёт 100·5/15
    assert WMA(5).step([0, 0, 0, 0, 100]) == pytest.approx(100 * 5 / 15)


def test_median_removes_single_spike():
    assert Median(5).step([30, 31, 100, 29, 30]) == 30


def test_start_with_short_window():
    assert WMA(5).step([10, 20]) == pytest.approx((20 * 5 + 10 * 4) / 9)


def test_make_filter_unknown():
    with pytest.raises(ValueError):
        make_filter("kalman", 5)
