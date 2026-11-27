"""Иллюстрация дискретизации и квантования сигнала АЦП.

Запуск: python tools/plot_quantization.py [docs/quantization.png]
Верхний график: «аналоговый» сигнал, его отсчёты с периодом 1 с и результат
квантования 3-битным АЦП (8 уровней — чтобы ступеньки были видны глазом).
Нижний график: ошибка квантования 12-битного АЦП модуля во всём диапазоне 0–100 %.
"""

import math
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, ".")
from pc_monitor.device import dequantize, quantize  # noqa: E402


def analog(t):
    return 50 + 30 * math.sin(2 * math.pi * t / 12) + 8 * math.sin(2 * math.pi * t / 3.1)


def main():
    dst = sys.argv[1] if len(sys.argv) > 1 else "docs/quantization.png"
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 7))
    tc = [i / 100 for i in range(0, 2401)]
    a1.plot(tc, [analog(t) for t in tc], color="#9aa5b1", lw=1.5, label="Аналоговый сигнал")
    ts = list(range(0, 25))
    xs = [analog(t) for t in ts]
    a1.plot(ts, xs, "o", color="#1f5fbf", ms=5, label="Отсчёты (дискретизация, T = 1 с)")
    q3 = [dequantize(quantize(x, 3), 3) for x in xs]
    a1.step(ts, q3, where="post", color="#c0392b", lw=1.6, label="Квантование АЦП 3 бита (8 уровней)")
    for lvl in range(8):
        a1.axhline(lvl / 7 * 100, color="#c0392b", lw=0.4, alpha=0.35)
    a1.set_xlabel("Время, с"); a1.set_ylabel("%"); a1.set_ylim(-3, 103)
    a1.set_title("Дискретизация и квантование"); a1.grid(alpha=0.25); a1.legend(fontsize=8.5, loc="lower left")

    xs = [40 + i / 10000 for i in range(0, 3001)]   # шаг 0,0001 % — много точек на каждую ступень
    err = [dequantize(quantize(x, 12), 12) - x for x in xs]
    q = 100 / 4095
    a2.plot(xs, err, color="#1f5fbf", lw=0.6)
    a2.axhline(q / 2, color="#c0392b", ls="--", lw=1, label=f"±q/2 = ±{q/2:.4f} %".replace(".", ","))
    a2.axhline(-q / 2, color="#c0392b", ls="--", lw=1)
    a2.set_xlim(40, 40.3)
    a2.set_xlabel("Входное значение, % (участок 40–40,3 %)"); a2.set_ylabel("Ошибка, %")
    a2.set_title("Ошибка квантования АЦП 12 бит (шаг q = 100/4095 ≈ 0,0244 %)")
    a2.grid(alpha=0.25); a2.legend(fontsize=9, loc="upper right")
    fig.tight_layout(); fig.savefig(dst, dpi=150)
    print("Сохранено:", dst)


if __name__ == "__main__":
    main()
