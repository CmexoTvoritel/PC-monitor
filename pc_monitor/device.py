"""Модель аппаратного модуля сбора данных («виртуальный микроконтроллер»).

Модуль работает как плата на микроконтроллере: на каждом такте снимает показания
датчика, преобразует их 12-битным АЦП в целые коды, упаковывает в двоичный кадр
с порядковым номером и контрольной суммой CRC-16 и передаёт кадр по каналу связи.
"""

import struct
import time

HEADER = 0xAA55
NO_DATA = 0xFFFF                       # код «значение не получено»
# заголовок, номер кадра, время модуля в мс, код CPU, код RAM (little-endian)
FRAME = struct.Struct("<HHIHH")
CRC = struct.Struct("<H")
FRAME_SIZE = FRAME.size + CRC.size     # 12 + 2 = 14 байт


def crc16_ccitt(data: bytes, crc: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE: полином x¹⁶ + x¹² + x⁵ + 1 (0x1021), начальное значение 0xFFFF."""
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def quantize(percent, bits=12) -> int:
    """АЦП: процент 0…100 → целый код 0…2ⁿ−1 (округление до ближайшего уровня)."""
    top = (1 << bits) - 1
    if percent is None:
        return NO_DATA
    percent = max(0.0, min(100.0, float(percent)))
    return round(percent / 100.0 * top)


def dequantize(code, bits=12):
    """Обратное преобразование: код → процент; NO_DATA → None."""
    if code == NO_DATA:
        return None
    return code / ((1 << bits) - 1) * 100.0


def build_frame(seq, t_ms, cpu_code, ram_code) -> bytes:
    body = FRAME.pack(HEADER, seq & 0xFFFF, t_ms & 0xFFFFFFFF, cpu_code, ram_code)
    return body + CRC.pack(crc16_ccitt(body))


class DeviceModel:
    """Модель модуля: датчик → АЦП → формирователь кадра."""

    def __init__(self, sensor, bits=12, clock=time.monotonic):
        self.sensor = sensor
        self.bits = bits
        self.seq = 0
        self._clock = clock
        self._t0 = clock()

    def sample(self) -> bytes:
        raw = self.sensor.read()
        t_ms = int((self._clock() - self._t0) * 1000)
        frame = build_frame(self.seq,
                            t_ms,
                            quantize(raw.values.get("cpu"), self.bits),
                            quantize(raw.values.get("ram"), self.bits))
        self.seq = (self.seq + 1) & 0xFFFF
        return frame
