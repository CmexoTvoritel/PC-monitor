"""Служебные команды.

python -m pc_monitor.manage init      — создать ключи, базу данных и первого пользователя
python -m pc_monitor.manage adduser   — добавить пользователя
python -m pc_monitor.manage verify    — проверить коды HMAC всех записей
"""

import argparse
import getpass
import sqlite3
import sys

from .security import load_or_create_keys
from .settings_file import DB_PATH, KEYS_PATH
from .storage import Storage


def open_storage():
    keys = load_or_create_keys(KEYS_PATH)
    return Storage(DB_PATH, keys["hmac_key"])


def ask_user(storage):
    login = input("Логин: ").strip()
    if not login:
        sys.exit("Логин не может быть пустым")
    password = getpass.getpass("Пароль: ")
    if len(password) < 8:
        sys.exit("Пароль должен быть не короче 8 символов")
    if getpass.getpass("Повторите пароль: ") != password:
        sys.exit("Пароли не совпадают")
    try:
        storage.add_user(login, password)
    except sqlite3.IntegrityError:
        sys.exit(f"Пользователь {login} уже существует")
    print(f"Пользователь {login} создан")


def main():
    p = argparse.ArgumentParser(description="Служебные команды ПК-Монитора")
    p.add_argument("command", choices=["init", "adduser", "verify"])
    cmd = p.parse_args().command
    keys_existed = KEYS_PATH.exists()
    storage = open_storage()
    if cmd == "init":
        print(f"Ключи: {KEYS_PATH} ({'уже были' if keys_existed else 'созданы'})")
        print(f"База данных: {DB_PATH}")
        if storage.users_count() == 0:
            print("Создание первого пользователя")
            ask_user(storage)
        else:
            print("Пользователи уже есть; новый — командой adduser")
    elif cmd == "adduser":
        ask_user(storage)
    elif cmd == "verify":
        total, bad = storage.verify_all()
        print(f"Проверено записей: {total}, с неверным кодом HMAC: {bad}")
    storage.close()


if __name__ == "__main__":
    main()
