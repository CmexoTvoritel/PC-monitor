"""Веб-интерфейс ПК-Монитора (Flask).

Страницы: вход, текущая нагрузка, история с графиком и выгрузкой CSV,
журнал превышений, настройка порогов. Все страницы, кроме входа,
доступны только после авторизации.
"""

import csv
import io
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (Flask, Response, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)

from ..storage import to_utc_text

PERIOD_MIN, PERIOD_MAX, PERIOD_DEFAULT = 1, 1440, 60


def parse_period(raw):
    """Период истории в минутах; None, если значение недопустимо."""
    if raw is None or raw == "":
        return PERIOD_DEFAULT
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if PERIOD_MIN <= value <= PERIOD_MAX else None


def parse_threshold(raw):
    try:
        value = float(str(raw).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return value if 1 <= value <= 100 else None


def create_app(storage, recorder=None, session_secret=None):
    app = Flask(__name__)
    app.secret_key = session_secret or secrets.token_bytes(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True,    # cookie недоступна JavaScript
                      SESSION_COOKIE_SAMESITE="Lax")   # не отправляется со сторонних сайтов

    # ---------- защита форм от подделки запроса (CSRF) ----------

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
                abort(400, "Неверный токен формы")

    # ---------- авторизация ----------

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user_id = session.get("user_id")
            if user_id is None or storage.user_login(user_id) is None:
                session.pop("user_id", None)
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapper

    @app.context_processor
    def inject_user():
        uid = session.get("user_id")
        return {"current_user": storage.user_login(uid) if uid else None}

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = None
        if request.method == "POST":
            user_id = storage.check_login(request.form.get("login", "").strip(),
                                          request.form.get("password", ""))
            if user_id is not None:
                session.clear()                     # новая сессия после входа
                session["user_id"] = user_id
                target = request.args.get("next", "")
                return redirect(target if target.startswith("/") and not target.startswith("//")
                                else url_for("index"))
            error = "Неверный логин или пароль"
        return render_template("login.html", error=error)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------- текущая нагрузка ----------

    @app.route("/")
    @login_required
    def index():
        return render_template("index.html", metrics=storage.metrics(), page="index")

    @app.route("/api/current")
    @login_required
    def api_current():
        points = recorder.snapshot() if recorder else []
        return jsonify({
            "points": [{"t": to_utc_text(p["ts"]), "cpu": p["cpu"], "ram": p["ram"]} for p in points],
            "thresholds": storage.thresholds(),
            "alerts": storage.active_events(),
        })

    # ---------- история ----------

    def history_data(minutes):
        since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        return storage.read_measurements(since)

    @app.route("/history")
    @login_required
    def history():
        minutes = parse_period(request.args.get("min"))
        if minutes is None:
            return render_template("history.html", page="history", error=(
                f"Период должен быть целым числом от {PERIOD_MIN} до {PERIOD_MAX} минут"),
                minutes=request.args.get("min"), series=None), 400
        reading = history_data(minutes)
        series, summary = {"cpu": [], "ram": []}, {}
        for code, ts, value in reading.rows:
            series[code].append([int(ts.timestamp() * 1000), value])
        metrics = storage.metrics()
        for code, pts in series.items():
            vals = [v for _, v in pts]
            summary[code] = {"name": metrics[code]["name"], "count": len(vals),
                             "min": min(vals) if vals else None, "max": max(vals) if vals else None,
                             "avg": sum(vals) / len(vals) if vals else None,
                             "threshold": metrics[code]["threshold"]}
        return render_template("history.html", page="history", minutes=minutes, series=series,
                               summary=summary, damaged=reading.damaged, error=None)

    @app.route("/history.csv")
    @login_required
    def history_csv():
        minutes = parse_period(request.args.get("min"))
        if minutes is None:
            abort(400, "Неверный период")
        reading = history_data(minutes)
        names = {c: m["name"] for c, m in storage.metrics().items()}
        buf = io.StringIO()
        buf.write("﻿")                            # чтобы Excel распознал UTF-8
        w = csv.writer(buf, delimiter=";")
        w.writerow(["Время (местное)", "Метрика", "Значение, %"])
        for code, ts, value in reading.rows:
            w.writerow([ts.astimezone().strftime("%d.%m.%Y %H:%M:%S"), names[code],
                        f"{value:.2f}".replace(".", ",")])
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition":
                                 f"attachment; filename=pc_monitor_{minutes}min_{stamp}.csv"})

    # ---------- журнал и пороги ----------

    @app.route("/events")
    @login_required
    def events():
        return render_template("events.html", page="events", events=storage.list_events(),
                               metrics=storage.metrics())

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings():
        errors = {}
        if request.method == "POST":
            values = {}
            for code in ("cpu", "ram"):
                v = parse_threshold(request.form.get(code))
                if v is None:
                    errors[code] = "Введите число от 1 до 100"
                else:
                    values[code] = v
            if not errors:
                storage.set_thresholds(values, session["user_id"])
                flash("Пороги сохранены")
                return redirect(url_for("settings"))
        return render_template("settings.html", page="settings", metrics=storage.metrics(),
                               errors=errors, form=request.form)

    @app.errorhandler(400)
    def bad_request(e):
        return render_template("error.html", message=e.description), 400

    return app
