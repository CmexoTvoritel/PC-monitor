"""Поток сбора данных: синхронизация → источник → обработчик → получатели результатов.

Сбор работает в отдельном фоновом потоке, чтобы в ЛР № 4 основной поток мог
обслуживать веб-сервер (две параллельные области диаграммы состояний ЛР № 1).
"""

import threading

from .processing import Processor
from .sampler import Sampler


class Acquisition(threading.Thread):
    def __init__(self, source, settings, sinks=(), count=None):
        super().__init__(name="acquisition", daemon=True)
        self.source = source
        self.processor = Processor(settings)
        self.sampler = Sampler(settings.period_s)
        self.sinks = list(sinks)          # функции, получающие результаты каждого такта
        self.count = count
        self.error = None

    def run(self):
        try:
            for _ in self.sampler.ticks(self.count):
                results = self.processor.process(self.source.read())
                for sink in self.sinks:
                    sink(results)
        except Exception as exc:          # ошибка не должна теряться молча
            self.error = exc

    def stop(self):
        self.sampler.stop()
