"""SDR lab 5, task 2, question 1. Run with Python 3, NumPy, SciPy and Matplotlib."""
from pathlib import Path
import numpy as np
from scipy.special import erfc, erfcinv
import matplotlib.pyplot as plt
from matplotlib.ticker import LogFormatterMathtext, NullLocator


def ber(db):
    """Average bit energy, equiprobable bits and AWGN. See theory, eqs. 2 and 3."""
    gamma = 10.0 ** (np.asarray(db) / 10.0)
    bpsk = 0.5 * erfc(np.sqrt(gamma))
    ask_coh = 0.5 * erfc(np.sqrt(gamma / 2.0))
    ask_env = 0.5 * np.exp(-gamma / 2.0)  # Lab manual approximation, not exact.
    return bpsk, ask_coh, ask_env


def plot_ber():
    db = np.linspace(0.0, 14.0, 1401)
    curves = ber(db)
    target = 1e-3
    x = erfcinv(2.0 * target) ** 2
    crossing_db = 10.0 * np.log10([x, 2.0 * x, -2.0 * np.log(2.0 * target)])
    assert np.allclose(np.diag(ber(crossing_db)), target, rtol=1e-10, atol=0)
    styles = [
        ("BPSK", "#193E61", "-", "o"),
        ("Coherent ASK", "#008185", (0, (5, 2)), "s"),
        ("Envelope ASK (approx.)", "#BB531D", (0, (1, 1.65)), "^"),
    ]
    ink = "#172F45"
    fig, ax = plt.subplots(figsize=(10.6, 6.8), facecolor="white")
    fig.subplots_adjust(left=0.112, right=0.967, top=0.955, bottom=0.127)
    ax.set_xlim(0, 14)
    ax.set_ylim(1e-13, 1)
    ax.set_xticks(np.arange(15))
    ax.set_xlabel(r"$E_b/N_0$  (dB)", fontsize=15, color=ink, labelpad=8)
    ax.set_ylabel("Bit error rate (BER)", fontsize=14, color=ink, labelpad=8)
    ax.set_axisbelow(True)
    ax.grid(which="major", axis="both", color="#DBE5EB", linewidth=0.75)
    ax.tick_params(colors=ink, labelsize=11.5, length=0, pad=7)
    for edge in ax.spines.values():
        edge.set_color("#B6C8D3")

    ax.axhline(target, color="#71889A", linestyle=(0, (4, 4)), lw=1.2)
    for curve, xdb, (label, color, ls, marker) in zip(curves, crossing_db, styles):
        ax.semilogy(db, curve, color=color, lw=2.7, linestyle=ls,
                    dash_capstyle="round", solid_capstyle="round")
        ax.plot(xdb, target, color=color, marker=marker, markersize=9,
                markeredgewidth=1.25, markeredgecolor="white", zorder=5)
    ax.set_yticks(10.0 ** np.arange(-13, 1))
    ax.yaxis.set_major_formatter(LogFormatterMathtext())
    ax.yaxis.set_minor_locator(NullLocator())

    # The key also gives the required Eb/N0 at the three marked points.
    key = ax.inset_axes([0.038, 0.07, 0.537, 0.328])
    key.set(xlim=(0, 1), ylim=(0, 1), xticks=[], yticks=[])
    for side in key.spines.values():
        side.set_visible(False)
    key.text(0.04, 0.83, r"$E_b/N_0$ required for BER $=10^{-3}$",
             fontsize=13, color=ink, va="center")
    key.plot([0.04, 0.96], [0.698, 0.698], color="#CBD8E0", lw=1.1)
    for y, xdb, (label, color, ls, marker) in zip([0.57, 0.35, 0.13], crossing_db, styles):
        key.plot([0.04, 0.19], [y, y], color=color, lw=2.7,
                 linestyle=ls, dash_capstyle="round")
        key.plot(0.115, y, marker=marker, markersize=7, color=color)
        key.text(0.225, y, label, fontsize=12, color=ink, va="center")
        key.text(0.96, y, f"{xdb:.2f} dB", fontsize=12, color=color,
                 ha="right", va="center", fontweight="bold")
    output = Path(__file__).with_name("lab05_task2_q1_ber.png")
    fig.savefig(output, dpi=200, facecolor="white")
    plt.show()


if __name__ == "__main__":
    print("Eb/N0 (dB)     BPSK       Coherent ASK    Envelope ASK (approx.)")
    for value in range(0, 15, 2):
        b, a, e = ber(value)
        print(f"{value:>6}      {b:.6e}   {a:.6e}      {e:.6e}")
    plot_ber()
