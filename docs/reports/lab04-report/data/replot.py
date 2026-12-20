"""Recreate the two measured curves and check the threshold calculations.
Run with Python 3 and Matplotlib. No GNU Radio installation is required.
"""
import csv
from pathlib import Path
from math import log10, isfinite

ROOT = Path(__file__).resolve().parent


def read_rows(filename):
    with (ROOT / filename).open(encoding="utf-8", newline="") as inp:
        return list(csv.DictReader(inp))


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    points = [
        {key: float(value) for key, value in row.items()}
        for row in read_rows("eye_opening.csv")
        if isfinite(float(row["snr_db"]))
    ]
    points.sort(key=lambda row: row["snr_db"])
    data = {row["receiver"]: row for row in read_rows("thresholds.csv")}
    raw, matched = data["without_filter"], data["matched_filter"]
    gain = float(raw["snr_db"]) - float(matched["snr_db"])
    reference = 10 * log10(11)
    ratio_gain = 20 * log10(float(matched["noise_rms"]) / float(raw["noise_rms"]))
    print(f"Measured threshold gain: {gain:.2f} dB")
    print(f"11-sample reference: {reference:.2f} dB")
    print(f"Gain minus reference: {gain-reference:.2f} dB")
    print(f"Gain from the RMS ratio: {ratio_gain:.2f} dB")
    target = float(raw["target_opening"])
    for lo, hi in zip(points, points[1:]):
        if lo["eye_without"] <= target <= hi["eye_without"]:
            fraction = (target-lo["eye_without"])/(hi["eye_without"]-lo["eye_without"])
            crossing = lo["snr_db"] + fraction * (hi["snr_db"]-lo["snr_db"])
            print(f"Coarse linear interpolation without filtering: {crossing:.2f} dB")
            break

    fig, ax = plt.subplots(figsize=(8.2, 5.05), layout="constrained")
    for column, label, color, marker in [
        ("eye_matched", "With matched filter", "#116DA4", "o"),
        ("eye_without", "Without matched filter", "#CB611A", "s"),
    ]:
        ax.plot([row["snr_db"] for row in points], [row[column] for row in points],
                marker=marker, lw=2, color=color, label=label)
    ax.set(xlabel="Input SNR (dB)", ylabel="Normalized eye opening",
           xlim=(2,21), ylim=(-0.025,1.03), xticks=range(2,21,2),
           yticks=[i/10 for i in range(11)])
    ax.grid(color="#DDE6E9", lw=.75)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", frameon=False)
    ax.spines[["top","right"]].set_visible(False)
    fig.savefig(ROOT / "eye_opening_vs_snr.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
