# ПК-Монитор

Учебная информационная система наблюдения за нагрузкой компьютера.
Раз в секунду считывает загрузку процессора (CPU) и занятость оперативной памяти (RAM),
проверяет и сглаживает отсчёты, раз в 5 секунд сохраняет среднее значение в базу данных SQLite
с кодом целостности HMAC и показывает текущие значения, историю, графики и предупреждения
о превышении порогов в веб-интерфейсе.

Состояние: **ЛР № 4** — база данных, защита информации и веб-интерфейс. Система готова.

## Состав

| Модуль | Назначение |
| --- | --- |
| `pc_monitor/source.py` | Источник: счётчики ОС через библиотеку psutil |
| `pc_monitor/model.py` | Математическая модель датчика |
| `pc_monitor/device.py`, `link.py` | Модель аппаратного модуля: АЦП, кадры, CRC-16, канал, приёмник |
| `pc_monitor/sampler.py`, `acquisition.py` | Синхронизация выборки и поток сбора данных |
| `pc_monitor/ring_buffer.py`, `filters.py`, `processing.py` | Буфер, фильтры, обработка |
| `pc_monitor/schema.sql` | Схема базы данных |
| `pc_monitor/storage.py` | Прослойка над SQLite: сохранение и чтение данных |
| `pc_monitor/security.py` | Защита: PBKDF2 для паролей, HMAC для записей, ключи |
| `pc_monitor/recorder.py`, `alerts.py` | Приём обработанных данных, запись, контроль порогов |
| `pc_monitor/web/` | Веб-интерфейс (Flask, Chart.js) |
| `pc_monitor/manage.py` | Служебные команды: инициализация, пользователи, проверка |

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m pc_monitor.manage init       # ключи, база данных, первый пользователь
python -m pc_monitor.web               # сбор данных + веб-интерфейс http://127.0.0.1:5000
python -m pc_monitor.web --source model --device --loss 0.05 --corrupt 0.05   # с моделями из ЛР № 3

python -m pc_monitor.manage verify     # проверка кодов HMAC всех записей
python tools/tamper_demo.py 5          # демонстрация: подмена записи в обход программы
python -m pytest                       # автоматические тесты

python -m pc_monitor --duration 60     # консольный режим ЛР № 2–3 (без базы данных)
```

Файлы `pc_monitor.db` (база данных) и `config.local.json` (ключ HMAC и секрет сессии)
создаются при первом запуске и в репозиторий не попадают.
