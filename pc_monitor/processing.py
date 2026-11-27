"""Обработчик: проверка → буфер → фильтрация → агрегация раз в 5 с."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .config import METRICS, Settings
from .filters import make_filter
from .ring_buffer import RingBuffer
from .validation import is_valid


@dataclass(frozen=True)
class Processed:
    """Результат одного такта для одной метрики."""
    ts_utc: datetime
    metric: str
    raw: object                 # значение от источника как есть
    valid: bool
    smoothed: Optional[float]   # результат фильтра по последним `window` допустимым отсчётам
    stored: bool                # True — значение подлежит записи (раз в store_every тактов)
    agg: Optional[dict] = None  # мин./макс./среднее сырых отсчётов за интервал записи


class Processor:
    def __init__(self, settings: Settings = Settings()):
        self.s = settings
        self.buffers = {m: RingBuffer(settings.buffer_size) for m in METRICS}
        self.filters = {m: make_filter(settings.filter, settings.window) for m in METRICS}
        self.smoothed = {m: None for m in METRICS}
        self.rejected = {m: 0 for m in METRICS}
        self._interval = {m: [] for m in METRICS}   # допустимые отсчёты текущего 5-секундного интервала
        self._tick = 0

    def process(self, sample) -> list:
        self._tick += 1
        store_now = self._tick % self.s.store_every == 0
        results = []
        for m in METRICS:
            raw = sample.values.get(m)
            ok = is_valid(raw, self.s.min_value, self.s.max_value)
            buf = self.buffers[m]
            if ok:
                buf.append(raw)
                self._interval[m].append(raw)
                # фильтр пересчитывается только при поступлении допустимого отсчёта
                self.smoothed[m] = self.filters[m].step(buf.last(self.s.window))
            else:
                self.rejected[m] += 1          # недопустимый отсчёт пропускается
            smoothed = self.smoothed[m]
            agg = None
            if store_now:
                vals = self._interval[m]
                if vals:
                    agg = {"min": min(vals), "max": max(vals), "mean": sum(vals) / len(vals),
                           "count": len(vals)}
                self._interval[m] = []
            results.append(Processed(sample.ts_utc, m, raw, ok, smoothed,
                                     store_now and smoothed is not None, agg))
        return results
