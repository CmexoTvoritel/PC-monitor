"""Запуск: python -m pc_monitor [параметры]; список параметров: python -m pc_monitor -h"""

import argparse
import time
from pathlib import Path

from .acquisition import Acquisition
from .config import Settings
from .device import DeviceModel
from .filters import FILTERS
from .link import Channel, DeviceSource, Receiver
from .model import LoadModel
from .output import CsvWriter
from .source import PsutilSource


def _fmt(v):
    return "  —" if v is None else f"{v:5.1f}"


def console_sink(results):
    c, r = results
    mark = "  <- запись" if c.stored else ""
    flag = "" if c.valid and r.valid else "  ! отсчёт отброшен"
    print(f"{c.ts_utc:%H:%M:%S.%f}"[:12]
          + f" {_fmt(c.raw):>6} {_fmt(c.smoothed):>8} {_fmt(r.raw):>6} {_fmt(r.smoothed):>8}"
          + mark + flag, flush=True)


def build_source(args, settings):
    sensor = LoadModel(settings.period_s) if args.source == "model" else PsutilSource()
    if not args.device:
        return sensor, None
    device = DeviceModel(sensor, bits=settings.adc_bits)
    receiver = Receiver(settings.adc_bits)
    return DeviceSource(device, Channel(args.loss, args.corrupt), receiver), receiver


def run(args):
    settings = Settings(filter=args.filter)
    source, receiver = build_source(args, settings)
    writer = CsvWriter(args.out)
    count = None if args.duration is None else int(args.duration / settings.period_s)
    acq = Acquisition(source, settings, sinks=[writer.write, console_sink], count=count)

    chain = f"{args.source}" + (f" → модуль АЦП {settings.adc_bits} бит → канал → приёмник" if args.device else "")
    print(f"ПК-Монитор: источник {chain}, фильтр {settings.filter.upper()} N = {settings.window}")
    print("Ctrl+C — остановка")
    print(f"{'время UTC':<13}{'CPU':>7}{'сглаж.':>9}{'RAM':>7}{'сглаж.':>9}")
    t0 = time.monotonic()
    acq.start()
    try:
        while acq.is_alive():
            acq.join(0.2)
    except KeyboardInterrupt:
        acq.stop()
        acq.join()
    writer.close()
    if acq.error:
        raise acq.error

    p, s = acq.processor, acq.sampler
    j = s.jitter_stats()
    print(f"Готово: {time.monotonic() - t0:.1f} с, тактов: {j['ticks']}, пропущено: {s.missed}, "
          f"опоздание такта: среднее {j['mean_ms']:.1f} мс, макс. {j['max_ms']:.1f} мс")
    print(f"Отброшено отсчётов: {p.rejected}, в буфере: {len(p.buffers['cpu'])} из {settings.buffer_size}")
    if receiver:
        st = receiver.stats
        print(f"Канал: принято кадров {st.ok}, ошибок CRC {st.crc_errors}, "
              f"битых кадров {st.bad_frames}, потеряно {st.lost}")


def main():
    p = argparse.ArgumentParser(description="ПК-Монитор: приём и обработка нагрузки CPU/RAM")
    p.add_argument("--duration", type=float, default=None, help="длительность, с (по умолчанию — до Ctrl+C)")
    p.add_argument("--out", type=Path, default=Path("data"), help="папка для CSV-файлов")
    p.add_argument("--source", choices=["psutil", "model"], default="psutil",
                   help="источник: счётчики ОС или математическая модель")
    p.add_argument("--device", action="store_true",
                   help="передавать данные через модель аппаратного модуля (АЦП, кадры, CRC)")
    p.add_argument("--loss", type=float, default=0.0, help="вероятность потери кадра в канале")
    p.add_argument("--corrupt", type=float, default=0.0, help="вероятность искажения кадра в канале")
    p.add_argument("--filter", choices=list(FILTERS), default="sma", help="метод сглаживания")
    run(p.parse_args())


if __name__ == "__main__":
    main()
