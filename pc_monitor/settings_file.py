"""Пути к файлам системы."""

from pathlib import Path

DB_PATH = Path("pc_monitor.db")            # база данных (исключена из Git)
KEYS_PATH = Path("config.local.json")      # ключ HMAC и секрет сессии (исключены из Git)
KEEP_DAYS = 7                              # срок хранения измерений
HOST, PORT = "127.0.0.1", 5000             # сервер доступен только с этого компьютера
