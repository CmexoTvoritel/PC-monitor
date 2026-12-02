-- Схема базы данных «ПК-Монитор» (SQLite). Соответствует UML-диаграмме ЛР № 1.
-- Время хранится в UTC в формате ISO 8601: 2026-12-02T14:05:10.503Z

CREATE TABLE IF NOT EXISTS User (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    login          TEXT    NOT NULL UNIQUE,
    password_hash  TEXT    NOT NULL,              -- pbkdf2_sha256$повторы$соль$хэш
    created_at_utc TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS Metric (
    metric_id  INTEGER PRIMARY KEY,
    code       TEXT    NOT NULL UNIQUE CHECK (code IN ('cpu', 'ram')),
    name       TEXT    NOT NULL,
    unit       TEXT    NOT NULL DEFAULT '%',
    threshold  REAL    NOT NULL CHECK (threshold BETWEEN 1 AND 100),
    updated_by INTEGER REFERENCES User(user_id) ON DELETE SET NULL   -- кто последним менял порог
);

CREATE TABLE IF NOT EXISTS Measurement (
    measurement_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    metric_id       INTEGER NOT NULL REFERENCES Metric(metric_id),
    measured_at_utc TEXT    NOT NULL,
    value           REAL    NOT NULL CHECK (value BETWEEN 0 AND 100),
    mac             BLOB    NOT NULL,             -- HMAC-SHA256(metric_id | время | значение)
    UNIQUE (metric_id, measured_at_utc)           -- одно измерение не записывается дважды
);

CREATE TABLE IF NOT EXISTS Event (
    event_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    metric_id      INTEGER NOT NULL REFERENCES Metric(metric_id),
    started_at_utc TEXT    NOT NULL,
    ended_at_utc   TEXT,                          -- NULL: превышение продолжается
    max_value      REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_event_open ON Event (metric_id, ended_at_utc);

INSERT OR IGNORE INTO Metric (metric_id, code, name, unit, threshold) VALUES
    (1, 'cpu', 'Загрузка процессора', '%', 80),
    (2, 'ram', 'Занятость памяти',    '%', 85);
