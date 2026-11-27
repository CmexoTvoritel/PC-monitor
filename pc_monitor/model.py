"""Математическая модель датчика нагрузки (генератор цифрового сигнала).

Используется для проверки и настройки обработки без реальной нагрузки:
модель воспроизводима (фиксированное зерно генератора) и знает «истинное»
значение сигнала без шума, с которым можно сравнивать результат фильтрации.
"""

import math
import random
from datetime import datetime, timezone

from .source import RawSample


class LoadModel:
    """Модель загрузки CPU и RAM в процентах.

    CPU = фон 35 % + медленное колебание 8·sin(2πt/60) + длительная нагрузка до 95 %
          на интервалах из `bursts` + белый шум σ = 3 % + редкие одиночные выбросы.
    RAM = 70 % + 4·sin(2πt/120) + шум σ = 0,3 %.
    """

    def __init__(self, period_s=1.0, seed=7, spike_prob=0.04,
                 bursts=((60, 90), (150, 155))):
        self.period = period_s
        self.k = 0
        self.rng = random.Random(seed)
        self.spike_prob = spike_prob
        self.bursts = bursts

    def true_cpu(self, t):
        base = 35 + 8 * math.sin(2 * math.pi * t / 60)
        if any(a <= t < b for a, b in self.bursts):
            base = 95.0
        return base

    def true_ram(self, t):
        return 70 + 4 * math.sin(2 * math.pi * t / 120)

    def step(self):
        """Следующий отсчёт: (время модели, истинные значения, зашумлённые значения)."""
        t = self.k * self.period
        self.k += 1
        tc, tr = self.true_cpu(t), self.true_ram(t)
        cpu = tc + self.rng.gauss(0, 3)
        if self.rng.random() < self.spike_prob:
            cpu += self.rng.uniform(40, 60)          # одиночный выброс
        ram = tr + self.rng.gauss(0, 0.3)
        clamp = lambda v: max(0.0, min(100.0, v))
        return t, {"cpu": tc, "ram": tr}, {"cpu": clamp(cpu), "ram": clamp(ram)}

    def read(self) -> RawSample:
        _, _, noisy = self.step()
        return RawSample(datetime.now(timezone.utc), noisy)
