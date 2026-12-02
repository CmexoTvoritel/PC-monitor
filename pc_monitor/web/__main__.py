"""Запуск системы: python -m pc_monitor.web [--source psutil|model] [--device ...]

Фоновый поток собирает и обрабатывает данные и записывает их в базу,
основной поток обслуживает веб-интерфейс http://127.0.0.1:5000
"""

import argparse
import logging
import sys

from ..acquisition import Acquisition
from ..config import Settings
from ..device import DeviceModel
from ..link import Channel, DeviceSource, Receiver
from ..model import LoadModel
from ..recorder import Recorder
from ..security import load_or_create_keys
from ..settings_file import DB_PATH, HOST, KEEP_DAYS, KEYS_PATH, PORT
from ..source import PsutilSource
from ..storage import Storage
from . import create_app


def main():
    p = argparse.ArgumentParser(description="ПК-Монитор: сбор данных и веб-интерфейс")
    p.add_argument("--source", choices=["psutil", "model"], default="psutil")
    p.add_argument("--device", action="store_true", help="через модель аппаратного модуля")
    p.add_argument("--loss", type=float, default=0.0)
    p.add_argument("--corrupt", type=float, default=0.0)
    p.add_argument("--port", type=int, default=PORT)
    args = p.parse_args()

    if not KEYS_PATH.exists():
        sys.exit("Нет файла ключей. Сначала выполните: python -m pc_monitor.manage init")
    keys = load_or_create_keys(KEYS_PATH)
    storage = Storage(DB_PATH, keys["hmac_key"])
    if storage.users_count() == 0:
        sys.exit("Нет пользователей. Выполните: python -m pc_monitor.manage init")

    settings = Settings()
    sensor = LoadModel(settings.period_s) if args.source == "model" else PsutilSource()
    source = sensor
    if args.device:
        source = DeviceSource(DeviceModel(sensor, bits=settings.adc_bits),
                              Channel(args.loss, args.corrupt), Receiver(settings.adc_bits))

    recorder = Recorder(storage, keep_days=KEEP_DAYS)
    acquisition = Acquisition(source, settings, sinks=[recorder])
    acquisition.start()

    app = create_app(storage, recorder, keys["session_secret"])
    logging.getLogger("werkzeug").setLevel(logging.WARNING)   # не печатать каждый запрос
    print(f"ПК-Монитор запущен: источник {args.source}{' через модуль' if args.device else ''}, "
          f"база {DB_PATH}")
    print(f"Откройте в браузере http://{HOST}:{args.port}   (Ctrl+C — остановка)")
    try:
        app.run(host=HOST, port=args.port, threaded=True, use_reloader=False)
    finally:
        acquisition.stop()
        acquisition.join(3)
        storage.close()
        print(f"Остановлено. Записано значений: {recorder.saved}")


if __name__ == "__main__":
    main()
