"""Analyze the two CF32 captures for the cabled FM experiment."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import fft, signal, special


FS = 240_000
FFT_LENGTH = 32_768
PROJECT = Path(__file__).resolve().parents[1]
BLUE = "#265f93"
TEAL = "#146e65"
ORANGE = "#b0762c"
GRID = "#dbe5ea"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "pdf.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#8b9da8",
})


def estimate_tone(instantaneous_hz):
    window = signal.windows.hann(instantaneous_hz.size, sym=False)
    nfft = fft.next_fast_len(2 * instantaneous_hz.size)
    spectrum = abs(fft.rfft((instantaneous_hz - instantaneous_hz.mean()) * window, n=nfft))
    frequencies = fft.rfftfreq(nfft, 1 / FS)
    search = np.flatnonzero((frequencies >= 500) & (frequencies <= 4500))
    peak = search[np.argmax(spectrum[search])]
    left, middle, right = np.log(spectrum[peak - 1:peak + 2])
    offset = (left - right) / (2 * (left - 2 * middle + right))
    return (peak + offset) * FS / nfft


def power_interval(samples, length):
    frequencies, psd = signal.welch(
        samples, fs=FS, window="hann", nperseg=length, noverlap=length // 2,
        detrend=False, return_onesided=False, scaling="density",
    )
    frequencies, psd = fft.fftshift(frequencies), fft.fftshift(psd)
    bin_width = FS / length
    edges = np.r_[frequencies - bin_width / 2, frequencies[-1] + bin_width / 2]
    cumulative = np.r_[0.0, np.cumsum(psd, dtype=np.float64)]
    cumulative /= cumulative[-1]
    low, high = np.interp([0.005, 0.995], cumulative, edges)
    return frequencies, psd, edges, cumulative, low, high


def analyze(path):
    if path.stat().st_size % 8:
        raise ValueError(f"File does not contain whole float32 I/Q pairs: {path.name}")
    samples = np.fromfile(path, dtype="<c8")
    if samples.size < 2 * FFT_LENGTH or not np.isfinite(samples).all() or not np.any(samples):
        raise ValueError(f"Expected finite, nonzero I/Q samples for Welch analysis: {path.name}")

    instantaneous_hz = np.angle(samples[1:] * samples[:-1].conj()).astype(float) * FS / (2 * np.pi)
    tone = estimate_tone(instantaneous_hz)
    fits = []
    n_blocks = max(1, int(np.ceil(instantaneous_hz.size / (0.5 * FS))))
    for part in np.array_split(instantaneous_hz, n_blocks):
        phase = 2 * np.pi * tone * np.arange(part.size) / FS
        basis = np.column_stack((np.ones(part.size), np.cos(phase), np.sin(phase)))
        offset, in_phase, quadrature = np.linalg.lstsq(basis, part, rcond=None)[0]
        fits.append((offset, np.hypot(in_phase, quadrature)))
    offset, deviation = np.median(fits, axis=0)

    frequencies, psd, edges, cumulative, low, high = power_interval(samples, FFT_LENGTH)
    checks = [power_interval(samples, size) for size in (FFT_LENGTH // 2, FFT_LENGTH * 2)]
    widths = [entry[-1] - entry[-2] for entry in checks]
    orders = np.arange(-12, 13)
    centers = offset + tone * orders
    line_power = np.array([
        psd[abs(frequencies - center) <= 100].sum() * FS / FFT_LENGTH
        for center in centers
    ])
    relative_lines = 10 * np.log10(line_power / line_power.max())
    retained = centers[relative_lines >= -20]
    metrics = {
        "capture": path.name,
        "samples": samples.size,
        "duration_s": samples.size / FS,
        "tone_hz": tone,
        "deviation_hz": deviation,
        "fitted_center_hz": offset,
        "mean_iq_power_dbfs": 10 * np.log10(np.mean(abs(samples) ** 2)),
        "b99_low_hz": low,
        "b99_high_hz": high,
        "b99_hz": high - low,
        "b99_fft16384_hz": widths[0],
        "b99_fft65536_hz": widths[1],
        "b20_line_hz": np.ptp(retained),
        "power_outside_20khz_percent": 100 * psd[abs(frequencies) > 20_000].sum() / psd.sum(),
    }
    return metrics, (frequencies, psd, edges, cumulative), (orders, relative_lines)


def plot_power(results, path):
    figure, axes = plt.subplots(2, 2, figsize=(9.4, 4.9), sharex="col", layout="constrained")
    for (result, spectrum, _), color, col in zip(results, (BLUE, TEAL), axes.T):
        frequencies, psd, edges, cumulative = spectrum
        low, high = result["b99_low_hz"] / 1000, result["b99_high_hz"] / 1000
        spectrum_axis, cdf_axis = col
        for axis in col:
            axis.axvspan(low, high, color=color, alpha=0.08, linewidth=0)
            for edge in (low, high):
                axis.axvline(edge, color=color, linestyle="--", linewidth=0.8, alpha=0.9)
            axis.grid(axis="y", color=GRID, linewidth=0.7)
        in_view = abs(frequencies) <= 14_500
        spectrum_axis.plot(frequencies[in_view] / 1000, 10 * np.log10(psd[in_view] / psd.max()),
                           color=color, linewidth=0.85)
        title = f'Tone {result["tone_hz"] / 1000:.0f} kHz  |  99% bandwidth {result["b99_hz"] / 1000:.2f} kHz'
        spectrum_axis.set(title=title, ylim=(-72, 4), xlim=(-14, 14))
        in_view = abs(edges) <= 14_500
        cdf_axis.plot(edges[in_view] / 1000, 100 * cumulative[in_view], color=color, linewidth=1.35)
        cdf_axis.axhline(0.5, color=ORANGE, linewidth=0.9, linestyle=":")
        cdf_axis.axhline(99.5, color=ORANGE, linewidth=0.9, linestyle=":")
        cdf_axis.set(xlabel="Offset from 434 MHz (kHz)", ylim=(-6, 106), yticks=(0, 25, 50, 75, 100))
    axes[0, 0].set_ylabel("Relative PSD (dB)")
    axes[1, 0].set_ylabel("Cumulative power (%)")
    figure.savefig(path)
    plt.close(figure)


def plot_lines(results, path):
    figure, axes = plt.subplots(1, 2, figsize=(9.4, 2.65), sharey=True, layout="constrained")
    for (result, _, (orders, relative)), color, axis in zip(results, (BLUE, TEAL), axes):
        tone = round(result["tone_hz"] / 1000) * 1000
        theoretical = special.jv(orders, 5000 / tone) ** 2
        theoretical = 10 * np.log10(theoretical / theoretical.max())
        limit = 8 if tone == 1000 else 5
        shown = abs(orders) <= limit
        axis.axhline(-20, color=ORANGE, linestyle="--", linewidth=1)
        axis.scatter(orders[shown], relative[shown], color=color, s=23, label="I/Q measurement", zorder=3)
        axis.scatter(orders[shown], theoretical[shown], facecolors="none", edgecolors="#313846",
                     s=46, linewidths=0.85, label="Bessel prediction", zorder=4)
        tick_step = 2 if tone == 1000 else 1
        axis.set(title=f"Tone {tone / 1000:.0f} kHz", xlabel="Sideband order n", ylim=(-56, 4),
                 xlim=(-limit - 0.65, limit + 0.65), xticks=np.arange(-limit, limit + 1, tick_step))
        axis.grid(axis="y", color=GRID, linewidth=0.7)
    axes[0].set_ylabel("Line power relative to peak (dB)")
    axes[0].legend(loc="lower center", fontsize=8.1, ncols=2, frameon=False, columnspacing=1)
    figure.savefig(path)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs=2, type=Path, help="Paths of the two original .cf32 files")
    parser.add_argument("--out", type=Path, default=PROJECT, help="Output directory")
    args = parser.parse_args()
    results = sorted((analyze(path) for path in args.captures), key=lambda row: row[0]["tone_hz"])
    figures, data = args.out / "figures", args.out / "data"
    figures.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)
    rows = [result[0] for result in results]
    with (data / "iq_summary.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    plot_power(results, figures / "iq_power_bandwidth.pdf")
    plot_lines(results, figures / "iq_sideband_levels.pdf")
    for row in rows:
        print(f'{row["capture"]}: {row["duration_s"]:.3f} s, tone {row["tone_hz"]:.2f} Hz, '
              f'deviation {row["deviation_hz"]:.1f} Hz, B99 {row["b99_hz"] / 1000:.3f} kHz, '
              f'B20 {row["b20_line_hz"] / 1000:.3f} kHz')


if __name__ == "__main__":
    main()
