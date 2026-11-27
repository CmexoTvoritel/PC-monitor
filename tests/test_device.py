import pytest
from pc_monitor.device import (FRAME_SIZE, NO_DATA, DeviceModel, build_frame,
                               crc16_ccitt, dequantize, quantize)
from pc_monitor.source import RawSample


def test_crc16_reference_value():
    # контрольное значение стандарта CRC-16/CCITT-FALSE
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_quantize_range():
    assert quantize(0) == 0 and quantize(100) == 4095
    assert quantize(-5) == 0 and quantize(120) == 4095
    assert quantize(None) == NO_DATA


def test_quantization_error_is_half_step():
    step = 100 / 4095
    for i in range(1001):
        x = i / 10
        assert abs(dequantize(quantize(x)) - x) <= step / 2 + 1e-9


def test_frame_size_and_sequence():
    class Sensor:
        def read(self):
            return RawSample(None, {"cpu": 50.0, "ram": 25.0})
    dev = DeviceModel(Sensor())
    f1, f2 = dev.sample(), dev.sample()
    assert len(f1) == FRAME_SIZE == 14
    assert f1[2:4] == b"\x00\x00" and f2[2:4] == b"\x01\x00"   # номера 0 и 1


def test_frame_crc_changes_with_data():
    assert build_frame(1, 0, 100, 200)[-2:] != build_frame(1, 0, 101, 200)[-2:]
