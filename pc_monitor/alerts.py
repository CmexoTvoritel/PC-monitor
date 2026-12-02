"""Контроль порогов: «одно превышение — одно событие»."""


class ThresholdMonitor:
    """Сравнивает каждое записанное среднее значение с порогом из таблицы Metric.

    * значение выше порога и открытого события нет — открыть событие;
    * значение выше порога и событие открыто — обновить максимум;
    * значение не выше порога и событие открыто — закрыть событие.
    """

    def __init__(self, storage):
        self.storage = storage

    def check(self, code, ts, value):
        """Возвращает 'opened', 'continued', 'closed' или None."""
        threshold = self.storage.thresholds()[code]
        event = self.storage.open_event(code)
        if value > threshold:
            if event is None:
                self.storage.start_event(code, ts, value)
                return "opened"
            self.storage.raise_event_max(event["event_id"], value)
            return "continued"
        if event is not None:
            self.storage.end_event(event["event_id"], ts)
            return "closed"
        return None
