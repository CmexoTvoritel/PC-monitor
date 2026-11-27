"""Канал связи и приёмник кадров аппаратного модуля."""

import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .device import CRC, FRAME, FRAME_SIZE, HEADER, crc16_ccitt, dequantize
from .source import RawSample


class Channel:
    """Модель линии связи (например, UART) с помехами.

    loss    — вероятность потери кадра целиком;
    corrupt — вероятность искажения одного случайного бита кадра.
    """

    def __init__(self, loss=0.0, corrupt=0.0, seed=1):
        self.loss, self.corrupt = loss, corrupt
        self.rng = random.Random(seed)

    def transmit(self, frame: bytes):
        if self.rng.random() < self.loss:
            return None
        if self.rng.random() < self.corrupt:
            data = bytearray(frame)
            bit = self.rng.randrange(len(data) * 8)
            data[bit // 8] ^= 1 << (bit % 8)
            return bytes(data)
        return frame


@dataclass
class LinkStats:
    ok: int = 0
    crc_errors: int = 0
    bad_frames: int = 0     # неверная длина или заголовок
    lost: int = 0           # пропуски по номерам кадров
    gaps: list = field(default_factory=list)


class Receiver:
    """Приёмник: проверяет длину, заголовок и CRC, следит за номерами кадров."""

    def __init__(self, bits=12):
        self.bits = bits
        self.expected = None
        self.stats = LinkStats()
        self._rejected = 0     # кадры, отброшенные после последнего правильного

    def parse(self, frame):
        """Возвращает словарь значений в процентах или None, если кадр отброшен."""
        if frame is None:
            return None                                   # потеря выявится по номеру
        if len(frame) != FRAME_SIZE:
            self.stats.bad_frames += 1
            self._rejected += 1
            return None
        body, (crc,) = frame[:FRAME.size], CRC.unpack(frame[FRAME.size:])
        if crc16_ccitt(body) != crc:
            self.stats.crc_errors += 1
            self._rejected += 1
            return None
        header, seq, t_ms, cpu, ram = FRAME.unpack(body)
        if header != HEADER:
            self.stats.bad_frames += 1
            self._rejected += 1
            return None
        if self.expected is not None and seq != self.expected:
            gap = (seq - self.expected) & 0xFFFF          # учёт переполнения счётчика
            # пропуск номеров = отброшенные приёмником кадры + кадры, не дошедшие вовсе
            self.stats.lost += max(0, gap - self._rejected)
            self.stats.gaps.append((self.expected, seq))
        self._rejected = 0
        self.expected = (seq + 1) & 0xFFFF
        self.stats.ok += 1
        return {"cpu": dequantize(cpu, self.bits), "ram": dequantize(ram, self.bits)}


class DeviceSource:
    """Источник для обработчика: модуль → канал → приёмник.

    Отброшенный кадр превращается в отсчёт без значений, который обработчик
    не пропустит в буфер, — так же, как ошибку чтения psutil в ЛР № 2.
    """

    def __init__(self, device, channel=None, receiver=None):
        self.device = device
        self.channel = channel or Channel()
        self.receiver = receiver or Receiver(device.bits)

    def read(self) -> RawSample:
        values = self.receiver.parse(self.channel.transmit(self.device.sample()))
        return RawSample(datetime.now(timezone.utc), values or {"cpu": None, "ram": None})
