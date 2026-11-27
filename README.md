# ПК-Монитор

Учебная информационная система наблюдения за нагрузкой компьютера.
Раз в секунду считывает загрузку процессора (CPU) и занятость оперативной памяти (RAM),
проверяет и сглаживает отсчёты, раз в 5 секунд формирует значение для сохранения.

Состояние: **ЛР № 3** — добавлены модель аппаратного модуля сбора (АЦП 12 бит, кадры с CRC-16,
канал связи с помехами и приёмник), математическая модель датчика, цифровые фильтры
(КИХ, SMA, WMA, медиана, EMA), агрегация мин./макс./среднее, потокобезопасный буфер
и сбор данных в отдельном потоке. База данных, защита и веб-интерфейс появятся в ЛР № 4.

## Состав

| Модуль | Назначение |
| --- | --- |
| `pc_monitor/source.py` | Источник: счётчики ОС через библиотеку psutil |
| `pc_monitor/model.py` | Математическая модель датчика (сигнал с шумом и выбросами) |
| `pc_monitor/device.py` | Модель аппаратного модуля: АЦП, формирование кадров, CRC-16 |
| `pc_monitor/link.py` | Канал связи с помехами и приёмник кадров |
| `pc_monitor/sampler.py` | Синхронизация выборки: такт 1 с без дрейфа, учёт джиттера |
| `pc_monitor/acquisition.py` | Поток сбора данных |
| `pc_monitor/validation.py` | Проверка отсчёта: конечное число 0–100 % |
| `pc_monitor/ring_buffer.py` | Потокобезопасный кольцевой буфер на 600 отсчётов |
| `pc_monitor/filters.py` | Цифровые фильтры: КИХ, SMA, WMA, медиана, EMA |
| `pc_monitor/processing.py` | Обработчик: проверка → буфер → фильтр → агрегация |
| `pc_monitor/output.py` | Временная запись результатов в CSV |
| `pc_monitor/config.py` | Параметры системы |

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m pc_monitor --duration 120                     # счётчики ОС, как в ЛР № 2
python -m pc_monitor --device --duration 60             # через модель аппаратного модуля
python -m pc_monitor --device --loss 0.05 --corrupt 0.05 --duration 60   # с помехами в канале
python -m pc_monitor --source model --device --duration 60              # математическая модель
python -m pc_monitor --filter median                    # другой фильтр: sma | wma | median | ema

python tools/load_test.py              # (в другом окне) тестовая нагрузка на CPU по расписанию
python tools/plot_signal.py            # график data/samples.csv → docs/signal.png
python tools/compare_filters.py        # сравнение фильтров на модели → docs/filters.png
python tools/plot_quantization.py      # дискретизация и квантование → docs/quantization.png
python -m pytest                       # автоматические тесты
```
