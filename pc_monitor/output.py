"""Временное сохранение результатов в CSV (до появления базы данных в ЛР № 4)."""

import csv
import threading
from pathlib import Path


class CsvWriter:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self._raw_f = open(folder / "samples.csv", "w", newline="", encoding="utf-8")
        self._agg_f = open(folder / "aggregated.csv", "w", newline="", encoding="utf-8")
        self.raw = csv.writer(self._raw_f)
        self.agg = csv.writer(self._agg_f)
        self.raw.writerow(["ts_utc", "metric", "raw", "valid", "smoothed"])
        self.agg.writerow(["ts_utc", "metric", "value", "min", "max", "mean", "count"])
        self._lock = threading.Lock()

    def write(self, results):
        with self._lock:
            for r in results:
                sm = "" if r.smoothed is None else f"{r.smoothed:.2f}"
                raw = "" if r.raw is None else f"{r.raw:.2f}" if isinstance(r.raw, float) else r.raw
                ts = r.ts_utc.isoformat(timespec="milliseconds")
                self.raw.writerow([ts, r.metric, raw, int(r.valid), sm])
                if r.stored:
                    a = r.agg or {}
                    self.agg.writerow([ts, r.metric, f"{r.smoothed:.2f}",
                                       f"{a.get('min', 0):.2f}", f"{a.get('max', 0):.2f}",
                                       f"{a.get('mean', 0):.2f}", a.get("count", 0)])

    def close(self):
        with self._lock:
            self._raw_f.close()
            self._agg_f.close()
