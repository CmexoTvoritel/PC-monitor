"""Блок синхронизации выборки: формирует такты строго с заданным периодом."""

import threading
import time


class Sampler:
    """Генератор тактов с компенсацией дрейфа.

    Момент k-го такта вычисляется от момента старта: t_k = t0 + k·T,
    а не «предыдущий такт + T». Поэтому задержки обработки не накапливаются.
    Если обработка задержалась больше чем на период, пропущенные такты
    не догоняются пачкой, а отбрасываются и учитываются в счётчике `missed`.
    Для каждого такта измеряется опоздание относительно расчётного момента
    (джиттер): его среднее и максимум доступны в `jitter_stats()`.
    Остановка из другого потока — через событие `stop_event`.
    """

    def __init__(self, period_s: float, clock=time.monotonic, sleep=None, stop_event=None):
        if period_s <= 0:
            raise ValueError("Период должен быть положительным")
        self.period = period_s
        self._clock = clock
        self.stop_event = stop_event or threading.Event()
        # ожидание через событие позволяет прервать сон командой stop()
        self._sleep = sleep or (lambda d: self.stop_event.wait(d))
        self.missed = 0
        self._late_sum = 0.0
        self._late_max = 0.0
        self._late_n = 0

    def stop(self):
        self.stop_event.set()

    def ticks(self, count=None):
        """Выдаёт номера тактов 0, 1, 2, … ; count=None — до вызова stop()."""
        start = self._clock()
        k = 0
        while (count is None or k < count) and not self.stop_event.is_set():
            target = start + k * self.period
            delay = target - self._clock()
            if delay > 0:
                self._sleep(delay)
                if self.stop_event.is_set():
                    break
            elif -delay >= self.period:              # опоздали на целый период и больше
                skip = int(-delay // self.period)
                self.missed += skip
                k += skip
                if count is not None and k >= count:
                    break
                target = start + k * self.period
            late = max(0.0, self._clock() - target)
            self._late_sum += late
            self._late_max = max(self._late_max, late)
            self._late_n += 1
            yield k
            k += 1

    def jitter_stats(self):
        """Среднее и максимальное опоздание тактов, мс."""
        n = max(self._late_n, 1)
        return {"mean_ms": self._late_sum / n * 1000, "max_ms": self._late_max * 1000,
                "ticks": self._late_n}
