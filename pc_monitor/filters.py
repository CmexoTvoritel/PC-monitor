"""Предварительная обработка: цифровые фильтры и скользящие средние.

Все фильтры, кроме EMA, работают по окну из N последних отсчётов, которое
берётся из кольцевого буфера. Метод step(window) получает окно (старые → новые)
и возвращает сглаженное значение.
"""

import statistics


def moving_average(values) -> float:
    """Простое скользящее среднее (SMA) по переданному окну."""
    values = list(values)
    if not values:
        raise ValueError("Пустое окно")
    return sum(values) / len(values)


class FIRFilter:
    """Цифровой КИХ-фильтр: Yn = Σ X(n−j)·Bj, j = 0…N−1.

    coeffs[0] — коэффициент для самого нового отсчёта.
    Пока отсчётов меньше N, используются первые коэффициенты с перенормировкой,
    чтобы на старте результат оставался в единицах сигнала.
    """

    name = "fir"

    def __init__(self, coeffs):
        if not coeffs:
            raise ValueError("Нужен хотя бы один коэффициент")
        self.coeffs = list(coeffs)
        self.n = len(self.coeffs)

    def step(self, window):
        window = list(window)[-self.n:]
        if not window:
            raise ValueError("Пустое окно")
        newest_first = window[::-1]
        b = self.coeffs[:len(newest_first)]
        return sum(x * k for x, k in zip(newest_first, b)) / sum(b)


class SMA(FIRFilter):
    """Простое скользящее среднее — КИХ-фильтр с равными коэффициентами Bj = 1/N."""

    name = "sma"

    def __init__(self, n):
        super().__init__([1.0 / n] * n)


class WMA(FIRFilter):
    """Взвешенное скользящее среднее: вес отсчёта убывает линейно с его возрастом.

    Bj = (N − j) / (N·(N + 1)/2): самый новый отсчёт имеет вес N, самый старый — 1.
    """

    name = "wma"

    def __init__(self, n):
        total = n * (n + 1) / 2
        super().__init__([(n - j) / total for j in range(n)])


class Median:
    """Медианный фильтр (нелинейный): середина упорядоченного окна.

    Полностью убирает одиночные выбросы, если их в окне меньше половины.
    """

    name = "median"

    def __init__(self, n):
        self.n = n

    def step(self, window):
        window = list(window)[-self.n:]
        if not window:
            raise ValueError("Пустое окно")
        return statistics.median(window)


class ExponentialMovingAverage:
    """Экспоненциальное скользящее среднее (БИХ-фильтр).

    EMA = P·α + EMAprev·(1 − α), α = 2/(N + 1).
    """

    name = "ema"

    def __init__(self, n: int):
        if n < 1:
            raise ValueError("N должно быть не меньше 1")
        self.alpha = 2 / (n + 1)
        self.value = None

    def update(self, p: float) -> float:
        self.value = p if self.value is None else p * self.alpha + self.value * (1 - self.alpha)
        return self.value

    def step(self, window):
        """Использует только самый новый отсчёт окна: прошлое хранится в self.value."""
        return self.update(list(window)[-1])


FILTERS = {"sma": SMA, "wma": WMA, "median": Median, "ema": ExponentialMovingAverage}


def make_filter(kind: str, n: int):
    try:
        return FILTERS[kind](n)
    except KeyError:
        raise ValueError(f"Неизвестный фильтр: {kind}. Доступны: {', '.join(FILTERS)}") from None
