"""Программная прослойка над движком базы данных SQLite (хранилище).

Остальная программа не пишет SQL-запросы сама, а вызывает методы этого класса:
сохранить измерение, прочитать историю, открыть событие и т. д. Все запросы
параметризованы (знаки ?), поэтому подстановка SQL-кода через данные невозможна.
"""

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from . import security

SCHEMA = Path(__file__).with_name("schema.sql")
_DUMMY_HASH = f"pbkdf2_sha256${security.PBKDF2_ITERATIONS}${'00' * 16}${'00' * 32}"


def to_utc_text(ts: datetime) -> str:
    """datetime → «2026-12-02T14:05:10.503Z» (одинаковая длина, сортируется как текст)."""
    ts = ts.astimezone(timezone.utc)
    return ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z"


def from_utc_text(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class Reading:
    """Результат чтения истории: проверенные записи и число отброшенных."""
    rows: list          # [(metric_code, datetime_utc, value), ...] только с верным HMAC
    damaged: int        # записи с неверным кодом HMAC


class Storage:
    def __init__(self, path, hmac_key: bytes):
        self.path = str(path)
        self.key = hmac_key
        # одно соединение на программу; поток сбора и веб-сервер обращаются по очереди
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute("PRAGMA foreign_keys = ON")      # проверка внешних ключей
            self.conn.execute("PRAGMA journal_mode = WAL")     # чтение не блокирует запись
            self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
            self.conn.commit()
        self._metric_ids = {r["code"]: r["metric_id"]
                            for r in self.conn.execute("SELECT metric_id, code FROM Metric")}
        self._metric_codes = {v: k for k, v in self._metric_ids.items()}

    def close(self):
        with self.lock:
            self.conn.close()

    def metric_id(self, code: str) -> int:
        return self._metric_ids[code]

    # ---------- пользователи ----------

    def add_user(self, login: str, password: str) -> int:
        with self.lock, self.conn:
            cur = self.conn.execute(
                "INSERT INTO User (login, password_hash, created_at_utc) VALUES (?, ?, ?)",
                (login, security.hash_password(password), to_utc_text(datetime.now(timezone.utc))))
            return cur.lastrowid

    def check_login(self, login: str, password: str) -> Optional[int]:
        """user_id при верном логине и пароле, иначе None."""
        with self.lock:
            row = self.conn.execute("SELECT user_id, password_hash FROM User WHERE login = ?",
                                    (login,)).fetchone()
        if row is None:
            # такая же по времени проверка, чтобы по задержке ответа нельзя было узнать,
            # существует ли пользователь с таким логином
            security.verify_password(password, _DUMMY_HASH)
            return None
        return row["user_id"] if security.verify_password(password, row["password_hash"]) else None

    def user_login(self, user_id) -> Optional[str]:
        with self.lock:
            row = self.conn.execute("SELECT login FROM User WHERE user_id = ?", (user_id,)).fetchone()
        return row["login"] if row else None

    def users_count(self) -> int:
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM User").fetchone()[0]

    # ---------- метрики и пороги ----------

    def metrics(self) -> dict:
        """{'cpu': {...}, 'ram': {...}} с порогом и логином того, кто его менял."""
        with self.lock:
            rows = self.conn.execute(
                "SELECT m.code, m.name, m.unit, m.threshold, u.login AS updated_by "
                "FROM Metric m LEFT JOIN User u ON u.user_id = m.updated_by ORDER BY m.metric_id"
            ).fetchall()
        return {r["code"]: dict(r) for r in rows}

    def thresholds(self) -> dict:
        with self.lock:
            return {r["code"]: r["threshold"]
                    for r in self.conn.execute("SELECT code, threshold FROM Metric")}

    def set_thresholds(self, values: dict, user_id: int) -> None:
        with self.lock, self.conn:              # одна транзакция: либо оба порога, либо ни одного
            for code, threshold in values.items():
                self.conn.execute("UPDATE Metric SET threshold = ?, updated_by = ? WHERE code = ?",
                                  (float(threshold), user_id, code))

    # ---------- измерения ----------

    def save_measurement(self, code: str, ts: datetime, value: float) -> bool:
        """Записывает значение с кодом HMAC. False — такое измерение уже есть."""
        mid, t, v = self.metric_id(code), to_utc_text(ts), round(float(value), 2)
        mac = security.compute_mac(self.key, mid, t, v)
        with self.lock, self.conn:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO Measurement (metric_id, measured_at_utc, value, mac) "
                "VALUES (?, ?, ?, ?)", (mid, t, v, mac))
            return cur.rowcount == 1

    def read_measurements(self, since: datetime, code: Optional[str] = None) -> Reading:
        """Измерения начиная с момента since; запись с неверным HMAC не выдаётся."""
        sql = ("SELECT metric_id, measured_at_utc, value, mac FROM Measurement "
               "WHERE measured_at_utc >= ?")
        args = [to_utc_text(since)]
        if code:
            sql += " AND metric_id = ?"
            args.append(self.metric_id(code))
        sql += " ORDER BY measured_at_utc, metric_id"
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
        good, damaged = [], 0
        for r in rows:
            if security.verify_mac(self.key, r["metric_id"], r["measured_at_utc"], r["value"], r["mac"]):
                good.append((self._metric_codes[r["metric_id"]], from_utc_text(r["measured_at_utc"]),
                             r["value"]))
            else:
                damaged += 1
        return Reading(good, damaged)

    def verify_all(self) -> tuple:
        """(всего записей, повреждённых) — проверка всей таблицы измерений."""
        with self.lock:
            rows = self.conn.execute(
                "SELECT metric_id, measured_at_utc, value, mac FROM Measurement").fetchall()
        bad = sum(not security.verify_mac(self.key, r[0], r[1], r[2], r[3]) for r in rows)
        return len(rows), bad

    def cleanup(self, older_than_days: int = 7, now: Optional[datetime] = None) -> int:
        """Удаляет измерения старше срока хранения; возвращает число удалённых."""
        border = (now or datetime.now(timezone.utc)) - timedelta(days=older_than_days)
        with self.lock, self.conn:
            return self.conn.execute("DELETE FROM Measurement WHERE measured_at_utc < ?",
                                     (to_utc_text(border),)).rowcount

    # ---------- события превышения ----------

    def open_event(self, code: str) -> Optional[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(
                "SELECT event_id, max_value FROM Event WHERE metric_id = ? AND ended_at_utc IS NULL",
                (self.metric_id(code),)).fetchone()

    def start_event(self, code: str, ts: datetime, value: float) -> int:
        with self.lock, self.conn:
            return self.conn.execute(
                "INSERT INTO Event (metric_id, started_at_utc, max_value) VALUES (?, ?, ?)",
                (self.metric_id(code), to_utc_text(ts), round(float(value), 2))).lastrowid

    def raise_event_max(self, event_id: int, value: float) -> None:
        with self.lock, self.conn:
            self.conn.execute("UPDATE Event SET max_value = MAX(max_value, ?) WHERE event_id = ?",
                              (round(float(value), 2), event_id))

    def end_event(self, event_id: int, ts: datetime) -> None:
        with self.lock, self.conn:
            self.conn.execute("UPDATE Event SET ended_at_utc = ? WHERE event_id = ?",
                              (to_utc_text(ts), event_id))

    def active_events(self) -> list:
        with self.lock:
            rows = self.conn.execute(
                "SELECT e.event_id, m.code, m.name, m.threshold, e.started_at_utc, e.max_value "
                "FROM Event e JOIN Metric m ON m.metric_id = e.metric_id "
                "WHERE e.ended_at_utc IS NULL ORDER BY e.started_at_utc").fetchall()
        return [dict(r) for r in rows]

    def list_events(self, limit: int = 200) -> list:
        with self.lock:
            rows = self.conn.execute(
                "SELECT e.event_id, m.code, m.name, e.started_at_utc, e.ended_at_utc, e.max_value "
                "FROM Event e JOIN Metric m ON m.metric_id = e.metric_id "
                "ORDER BY e.started_at_utc DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
