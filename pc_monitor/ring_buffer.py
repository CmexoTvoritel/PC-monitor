"""Кольцевой буфер фиксированной ёмкости, безопасный для нескольких потоков."""

import threading


class RingBuffer:
    """Хранит последние `capacity` значений.

    Память выделяется один раз. Указатель записи движется по кругу:
    когда буфер заполнен, новое значение записывается на место самого старого.
    Поток сбора пишет в буфер, а веб-сервер (ЛР № 4) будет читать из него,
    поэтому все операции выполняются под блокировкой.
    """

    def __init__(self, capacity: int):
        if capacity <= 0:
            raise ValueError("Ёмкость буфера должна быть положительной")
        self._data = [None] * capacity
        self._capacity = capacity
        self._head = 0        # индекс, куда будет записано следующее значение
        self._size = 0
        self._lock = threading.Lock()

    def append(self, value) -> None:
        with self._lock:
            self._data[self._head] = value
            self._head = (self._head + 1) % self._capacity
            self._size = min(self._size + 1, self._capacity)

    def last(self, n: int) -> list:
        """Последние n значений в порядке поступления (если их меньше — сколько есть)."""
        with self._lock:
            n = min(n, self._size)
            start = (self._head - n) % self._capacity
            return [self._data[(start + i) % self._capacity] for i in range(n)]

    def items(self) -> list:
        """Всё содержимое буфера от самого старого значения к самому новому."""
        return self.last(self._capacity)

    def stats(self, n=None):
        """Минимум, максимум и среднее по последним n значениям (по всему буферу, если n не задано)."""
        values = self.last(n or self._capacity)
        if not values:
            return None
        return {"min": min(values), "max": max(values), "mean": sum(values) / len(values),
                "count": len(values)}

    @property
    def capacity(self) -> int:
        return self._capacity

    def __len__(self) -> int:
        with self._lock:
            return self._size
