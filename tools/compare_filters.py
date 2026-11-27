"""Сравнение фильтров на математической модели датчика.

Запуск: python tools/compare_filters.py [docs/filters.png]
Модель знает истинное значение сигнала, поэтому для каждого фильтра можно
посчитать ошибку относительно него, задержку реакции на ступеньку нагрузки
и остаток одиночных выбросов.
"""

import math
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, ".")
from pc_monitor.filters import make_filter          # noqa: E402
from pc_monitor.model import LoadModel              # noqa: E402
from pc_monitor.ring_buffer import RingBuffer       # noqa: E402

N = 5
SAMPLES = 240
NAMES = {"sma": "SMA", "wma": "WMA", "median": "Медиана", "ema": "EMA"}


def simulate():
    model = LoadModel(seed=7)
    t, true, noisy = [], [], []
    for _ in range(SAMPLES):
        ti, tr, nz = model.step()
        t.append(ti); true.append(tr["cpu"]); noisy.append(nz["cpu"])
    out = {}
    for kind in NAMES:
        f, buf, ys = make_filter(kind, N), RingBuffer(600), []
        for x in noisy:
            buf.append(x)
            ys.append(f.step(buf.last(N)))
        out[kind] = ys
    return t, true, noisy, out


EDGES = (60, 90, 150, 155)       # моменты включения и выключения нагрузки в модели


def steady(t, i):
    """Отсчёт вне переходных участков (±N с от скачков нагрузки)."""
    return i >= N and all(not (e - 1 <= t[i] < e + N + 1) for e in EDGES)


def metrics(t, true, noisy, ys, step_at=60, level=0.9):
    idx = [i for i in range(len(t)) if steady(t, i)]
    rmse = math.sqrt(sum((ys[i] - true[i]) ** 2 for i in idx) / len(idx))
    i0 = t.index(step_at)
    lo, hi = true[i0 - 1], true[i0]
    target = lo + level * (hi - lo)
    delay = next(t[i] - step_at for i in range(i0, len(t)) if ys[i] >= target)
    spikes = [i for i in idx if noisy[i] - true[i] > 25 and true[i] < 90]
    spike_left = max(ys[i] - true[i] for i in spikes) if spikes else 0.0
    return rmse, delay, spike_left, len(spikes)


def main():
    dst = sys.argv[1] if len(sys.argv) > 1 else "docs/filters.png"
    t, true, noisy, out = simulate()
    idx = [i for i in range(len(t)) if steady(t, i)]
    raw_rmse = math.sqrt(sum((noisy[i] - true[i]) ** 2 for i in idx) / len(idx))
    print(f"Без фильтра: СКО ошибки на установившихся участках {raw_rmse:.2f} %")
    print(f"{'Фильтр':<10}{'СКО, %':>8}{'задержка, с':>13}{'макс. остаток выброса, %':>27}")
    for kind, ys in out.items():
        rmse, delay, spike_left, n_sp = metrics(t, true, noisy, ys)
        print(f"{NAMES[kind]:<10}{rmse:>8.2f}{delay:>13.0f}{spike_left:>27.1f}")
    print(f"(выбросов в записи: {n_sp})")

    a, b = 30, 120
    sl = slice(a, b)
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(t[sl], noisy[sl], color="#9aa5b1", lw=1, marker=".", ms=3, label="Сигнал с шумом и выбросами")
    ax.plot(t[sl], true[sl], color="black", lw=1.2, ls=":", label="Истинное значение")
    styles = {"sma": ("#1f5fbf", "-"), "wma": ("#2e9c5a", "-"), "median": ("#c0392b", "-"), "ema": ("#d9822b", "--")}
    for kind, ys in out.items():
        c, ls = styles[kind]
        ax.plot(t[sl], ys[sl], color=c, ls=ls, lw=1.6, label=f"{NAMES[kind]}, N = {N}")
    ax.set_xlabel("Время, с"); ax.set_ylabel("Загрузка CPU, %")
    ax.set_title("Сравнение фильтров на модели датчика")
    ax.grid(alpha=0.3); ax.legend(fontsize=8.5, loc="upper left", ncol=2)
    fig.tight_layout(); fig.savefig(dst, dpi=150)
    print("Сохранено:", dst)


if __name__ == "__main__":
    main()
