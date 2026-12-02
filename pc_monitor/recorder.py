"""Блок приёма данных после обработки и блок сохранения.

Получает результаты каждого такта от потока сбора (как консоль и CSV в ЛР № 2–3),
записывает значения, подготовленные обработчиком для записи (раз в 5 с), в базу
данных с кодом HMAC, проверяет пороги и раз в час удаляет устаревшие измерения.
Также хранит последние отсчёты для графика текущей нагрузки на главной странице.
"""

import threading
import time

from .alerts import ThresholdMonitor
from .config import METRICS
from .ring_buffer import RingBuffer


class Recorder:
    def __init__(self, storage, keep_days=7, cleanup_every_s=3600, live_points=300,
                 clock=time.monotonic):
        self.storage = storage
        self.monitor = ThresholdMonitor(storage)
        self.keep_days = keep_days
        self.cleanup_every_s = cleanup_every_s
        self._clock = clock
        self._last_cleanup = None
        # последние 300 тактов (5 минут): время, сырое и сглаженное значение по каждой метрике
        self.live = RingBuffer(live_points)
        self.saved = 0
        self.errors = 0
        self._lock = threading.Lock()

    def __call__(self, results):
        by_metric = {r.metric: r for r in results}
        self.live.append({
            "ts": results[0].ts_utc,
            **{m: {"raw": by_metric[m].raw if by_metric[m].valid else None,
                   "smoothed": by_metric[m].smoothed} for m in METRICS},
        })
        for r in results:
            if not r.stored:
                continue
            try:
                if self.storage.save_measurement(r.metric, r.ts_utc, r.smoothed):
                    self.saved += 1
                # запись выполняется до проверки порога: событие связано с сохранённым значением
                self.monitor.check(r.metric, r.ts_utc, r.smoothed)
            except Exception:
                self.errors += 1        # ошибка записи не должна останавливать сбор
        now = self._clock()
        if self._last_cleanup is None or now - self._last_cleanup >= self.cleanup_every_s:
            self._last_cleanup = now
            self.storage.cleanup(self.keep_days)

    def snapshot(self):
        """Последние значения и ряд для графика: список словарей от старых к новым."""
        return self.live.items()
