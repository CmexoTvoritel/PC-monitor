"""Блок защиты информации.

* Пароли хранятся только в виде хэша PBKDF2-HMAC-SHA256 со случайной солью.
* Каждая запись измерения снабжается кодом HMAC-SHA256 — по нему при чтении
  проверяется, что запись не изменена в обход программы.
* Секретные ключи (ключ HMAC и секрет сессии) хранятся в отдельном файле
  конфигурации, а не в базе данных.
"""

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

PBKDF2_ITERATIONS = 600_000      # число повторов хэширования (рекомендация OWASP для SHA-256)
SALT_BYTES = 16
KEY_BYTES = 32                   # 256 бит


# ---------- пароли ----------

def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Возвращает строку «pbkdf2_sha256$повторы$соль$хэш» для хранения в базе."""
    salt = os.urandom(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Повторяет хэширование с той же солью и сравнивает результат."""
    try:
        algo, iterations, salt_hex, hash_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iterations))
    # сравнение за постоянное время: по времени ответа нельзя угадать совпадающие байты
    return hmac.compare_digest(digest.hex(), hash_hex)


# ---------- целостность записей ----------

def mac_message(metric_id: int, measured_at_utc: str, value: float) -> bytes:
    """Данные записи, от которых считается код: метрика | время | значение."""
    return f"{metric_id}|{measured_at_utc}|{value:.2f}".encode("utf-8")


def compute_mac(key: bytes, metric_id: int, measured_at_utc: str, value: float) -> bytes:
    return hmac.new(key, mac_message(metric_id, measured_at_utc, value), hashlib.sha256).digest()


def verify_mac(key: bytes, metric_id: int, measured_at_utc: str, value: float, mac: bytes) -> bool:
    return hmac.compare_digest(compute_mac(key, metric_id, measured_at_utc, value), bytes(mac))


# ---------- ключи ----------

def load_or_create_keys(path: Path) -> dict:
    """Читает ключи из файла; при первом запуске создаёт файл со случайными ключами.

    Файл доступен для чтения только владельцу (права 600) и исключён из Git.
    """
    path = Path(path)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"hmac_key": secrets.token_hex(KEY_BYTES),
                "session_secret": secrets.token_hex(KEY_BYTES)}
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:          # на некоторых файловых системах права не меняются
            pass
    return {"hmac_key": bytes.fromhex(data["hmac_key"]),
            "session_secret": bytes.fromhex(data["session_secret"])}
