"""Демонстрация защиты целостности: изменение записи в обход программы.

Запуск: python tools/tamper_demo.py [новое_значение]
Скрипт открывает файл базы данных напрямую (как это сделал бы злоумышленник
с помощью любой программы для SQLite) и меняет значение последнего измерения
загрузки процессора. Код HMAC он пересчитать не может — ключ хранится вне базы.
После этого программа обнаружит изменённую запись: python -m pc_monitor.manage verify
"""

import sqlite3
import sys

new_value = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
conn = sqlite3.connect("pc_monitor.db")
row = conn.execute(
    "SELECT measurement_id, measured_at_utc, value FROM Measurement "
    "WHERE metric_id = 1 ORDER BY measured_at_utc DESC LIMIT 1").fetchone()
if row is None:
    sys.exit("В базе ещё нет измерений")
mid, ts, old = row
conn.execute("UPDATE Measurement SET value = ? WHERE measurement_id = ?", (new_value, mid))
conn.commit()
print(f"Запись {mid} ({ts}): загрузка CPU {old} % заменена на {new_value} % без изменения кода HMAC")
