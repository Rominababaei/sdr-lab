"""Reproduce the figures for the PLL bandwidth sweep and weak-signal comparison."""

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, NullLocator

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "figures"
INK = "#1b2936"
GRID = "#dce6eb"
TEAL = "#14796e"
DEMOD = "#245d98"
PLL = "#b9443e"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.labelcolor": INK,
    "axes.titlecolor": INK,
    "axes.edgecolor": "#8d9ea8",
    "xtick.color": INK,
    "ytick.color": INK,
    "text.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
})


def read_table(number):
    with (ROOT / "data" / f"table_{number}.csv").open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def series(rows, column):
    return [float(row[column]) if row[column] else float("nan") for row in rows]


def style(axis):
    axis.grid(axis="y", color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)


def plot_sweep(rows):
    setting = series(rows, "pll_bw")
    level = series(rows, "pilot_pll_minus_discriminator_dB")
    figure, axis = plt.subplots(figsize=(8.6, 2.62), layout="constrained")
    style(axis)
    axis.set_xscale("log")
    axis.set_xlim(0.66, 0.016)
    axis.set_ylim(-57.5, 6)
    axis.xaxis.set_major_locator(FixedLocator(setting))
    axis.xaxis.set_minor_locator(NullLocator())
    axis.set_xticklabels([f"{value:.2f}" for value in setting])
    axis.axhline(0, color="#8d9ea8", linewidth=0.85)
    axis.plot(setting, level, color=TEAL, linewidth=1.7, marker="o", markersize=5.0)
    for x, y in zip(setting, level):
        axis.annotate(f"{y:.1f}", (x, y), xytext=(0, -12), textcoords="offset points",
                      ha="center", color=TEAL, fontsize=9.2)
    axis.set(xlabel="PLL loop-bandwidth setting (rad/sample)",
             ylabel="19 kHz pilot: PLL minus\nquadrature demod (dB)")
    figure.savefig(FIGURES / "pilot_attenuation_sweep.pdf")
    plt.close(figure)


def plot_weak_signal(rows):
    gain = series(rows, "rf_gain_dB")
    q_pilot = series(rows, "discriminator_pilot19_dB")
    p_pilot = series(rows, "pll_pilot19_dB")
    q_noise = series(rows, "discriminator_noise17_dB")
    p_noise = series(rows, "pll_noise17_dB")
    q_ratio = [pilot - noise for pilot, noise in zip(q_pilot, q_noise)]
    p_ratio = [pilot - noise for pilot, noise in zip(p_pilot, p_noise)]

    figure, (levels, difference) = plt.subplots(1, 2, figsize=(9.4, 3.6), layout="constrained")
    for axis in (levels, difference):
        style(axis)
        axis.set(xlabel="RF gain (dB)", xticks=gain, xlim=(28.6, 41.4))

    levels.plot(gain, q_pilot, color=DEMOD, marker="o", label="Quad: pilot")
    levels.plot(gain, p_pilot, color=PLL, marker="o", label="PLL: pilot")
    levels.plot(gain, q_noise, color=DEMOD, marker="s", linestyle="--", label="Quad: noise")
    levels.plot(gain, p_noise, color=PLL, marker="s", linestyle="--", label="PLL: noise")
    levels.set(title="Pilot and nearby noise levels", ylabel="Relative level (dB)", ylim=(-66, -35))
    levels.legend(loc="upper center", bbox_to_anchor=(0.5, -0.23), frameon=False,
                  ncols=2, fontsize=8.5, columnspacing=1.1)

    difference.plot(gain, q_ratio, color=DEMOD, marker="o", label="Quadrature demod")
    difference.plot(gain, p_ratio, color=PLL, marker="o", label="PLL")
    difference.set(title="Pilot above 17 kHz noise", ylabel="Level difference (dB)", ylim=(0, 13.4))
    difference.text(30, 5.2, "Pilot not\nresolved", ha="center", va="center",
                    fontsize=8.6, color="#526371")
    for values, color in ((q_ratio, DEMOD), (p_ratio, PLL)):
        for x, y in zip(gain[1:], values[1:]):
            offset = (-7 if x == 40 else 0, 7)
            difference.annotate(f"{y:.2f}", (x, y), xytext=offset,
                                textcoords="offset points", ha="center", fontsize=8.7, color=color)
    difference.legend(loc="upper center", bbox_to_anchor=(0.5, -0.23),
                      frameon=False, ncols=2, fontsize=8.5, columnspacing=1.1)
    figure.savefig(FIGURES / "weak_signal_comparison.pdf")
    plt.close(figure)


if __name__ == "__main__":
    plot_sweep(read_table(5))
    plot_weak_signal(read_table(6))
