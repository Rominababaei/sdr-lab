"""Rebuild the annotated MPX spectrum from the lab's complex64 I/Q capture."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
import numpy as np
from scipy.signal import welch

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SAMPLE_RATE = 240_000
DEVIATION_HZ = 75_000
ANALYSIS_SECONDS = 10
DISPLAY_FFT = 4096
PILOT_FFT = 240_000
IQ_DTYPE = np.dtype("<c8")


def spectrum(mpx, fft_size):
    return welch(
        mpx,
        fs=SAMPLE_RATE,
        window="blackmanharris",
        nperseg=fft_size,
        noverlap=fft_size // 2,
        detrend="constant",
        return_onesided=True,
        scaling="density",
    )


def power_db(power):
    return 10 * np.log10(np.maximum(power, np.finfo(np.float32).tiny))


def median_power(frequencies, density, low, high):
    in_band = (frequencies >= low) & (frequencies <= high)
    return float(np.median(density[in_band]))


def estimate_pilot(mpx):
    frequencies, density = spectrum(mpx, PILOT_FFT)
    candidates = np.flatnonzero((frequencies >= 18_800) & (frequencies <= 19_200))
    peak = candidates[np.argmax(density[candidates])]
    before, center, after = power_db(density[peak - 1 : peak + 2])
    bin_offset = (before - after) / (2 * (before - 2 * center + after))
    return float(frequencies[peak] + bin_offset * SAMPLE_RATE / PILOT_FFT)


def plot_spectrum(path, frequencies, density, pilot_hz):
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42})
    fig, (overview, detail) = plt.subplots(
        nrows=2,
        figsize=(8.1, 5.7),
        height_ratios=(2.0, 1.1),
        layout="constrained",
    )
    frequency_khz = frequencies / 1000
    level_db = power_db(density)
    blue = "#124D78"
    rds_fill = "#F4DFAD"
    for ax in (overview, detail):
        ax.axvspan(54.6, 59.4, color=rds_fill, alpha=0.55, linewidth=0)
        ax.plot(frequency_khz, level_db, color=blue, linewidth=0.8)
        ax.set_ylabel("PSD (dB/Hz)")
        ax.set_xlabel("Baseband frequency (kHz)")
        ax.grid(axis="y", color="#DCE4E9", linewidth=0.65)
        ax.spines[["top", "right"]].set_visible(False)

    overview.axvspan(0, 15.02, color="#CEE8E4", alpha=0.6, linewidth=0)
    overview.axvspan(23.00, 53.02, color="#DDE8F2", alpha=0.6, linewidth=0)
    for edge in (15.02, 23.00, 53.02):
        overview.axvline(edge, color="#658396", linewidth=0.75, linestyle=":")
        overview.text(edge, -78.3, f"{edge:.2f}", ha="center", fontsize=8, color="#334C5D")
    overview.axvline(pilot_hz / 1000, color="#9D4616", linewidth=0.9, linestyle="--")
    overview.text(20.1, -42, f"Pilot {pilot_hz / 1000:.5f} kHz", color="#8E3D13")
    overview.text(7.5, -37, "$L+R$", ha="center", color="#205A55")
    overview.text(38, -52.5, "$L-R$ band", ha="center", color="#355571")
    overview.text(57, -42, "RDS search\nregion", ha="center", color="#754E08")
    overview.set(xlim=(0, 80), ylim=(-80, -34), title="90 MHz station • 10 s of recorded I/Q")

    detail.axvline(57, color="#8E6315", linewidth=0.8, linestyle="--")
    detail.set(xlim=(52, 62), ylim=(-69, -61.5), title="Detail around the nominal RDS subcarrier")
    detail.set_yticks([-68, -66, -64, -62])
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path, help="Raw little-endian .cf32 capture")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]

    file_size = args.recording.stat().st_size
    if file_size % IQ_DTYPE.itemsize:
        parser.error("The recording size is not a multiple of one complex64 sample.")
    samples_total = file_size // IQ_DTYPE.itemsize
    samples_used = SAMPLE_RATE * ANALYSIS_SECONDS
    if samples_total < samples_used:
        parser.error("The recording contains fewer than 10 seconds at 240 kS/s.")
    iq = np.fromfile(args.recording, dtype=IQ_DTYPE, count=samples_used)
    if not np.all(np.isfinite(iq)):
        parser.error("The selected I/Q samples contain nonfinite values.")

    scale = SAMPLE_RATE / (2 * np.pi * DEVIATION_HZ)
    mpx = scale * np.angle(iq[1:] * iq[:-1].conj())
    frequencies, density = spectrum(mpx, DISPLAY_FFT)
    pilot_hz = estimate_pilot(mpx)
    noise_17 = median_power(frequencies, density, 16_500, 17_500)
    noise_65 = median_power(frequencies, density, 64_500, 65_500)
    rds_band = median_power(frequencies, density, 54_600, 59_400)
    rds_low_flank = median_power(frequencies, density, 53_000, 54_500)
    rds_high_flank = median_power(frequencies, density, 59_500, 61_000)
    rds_background = (rds_low_flank + rds_high_flank) / 2
    with args.recording.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()

    summary = {
        "input_name": args.recording.name,
        "input_sha256": digest,
        "input_bytes": file_size,
        "input_encoding": "little-endian interleaved I/Q, complex64",
        "sample_rate_hz": SAMPLE_RATE,
        "iq_samples_in_recording": samples_total,
        "recording_duration_s": samples_total / SAMPLE_RATE,
        "iq_samples_analyzed_from_start": samples_used,
        "analysis_duration_s": ANALYSIS_SECONDS,
        "mpx_samples": int(mpx.size),
        "normalization_deviation_hz": DEVIATION_HZ,
        "psd_welch_window": "Blackman-Harris",
        "psd_fft_samples": DISPLAY_FFT,
        "psd_overlap_samples": DISPLAY_FFT // 2,
        "psd_bin_spacing_hz": SAMPLE_RATE / DISPLAY_FFT,
        "pilot_refinement_fft_samples": PILOT_FFT,
        "pilot_estimate_hz": pilot_hz,
        "noise_window_half_width_hz": 500,
        "noise_17k_median_db_per_hz": float(power_db(noise_17)),
        "noise_65k_median_db_per_hz": float(power_db(noise_65)),
        "noise_65k_minus_17k_db": float(power_db(noise_65 / noise_17)),
        "rds_region_median_minus_adjacent_medians_db": float(power_db(rds_band / rds_background)),
    }
    (project / "data" / "offline_summary_90MHz.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    np.savetxt(
        project / "data" / "offline_psd_90MHz.csv",
        np.column_stack((frequencies, density, power_db(density))),
        fmt=("%.8f", "%.9e", "%.6f"),
        delimiter=",",
        header="frequency_hz,psd_normalized_deviation_squared_per_hz,psd_db_per_hz",
        comments="",
    )
    plot_spectrum(project / "figures" / "mpx_spectrum_90MHz.pdf", frequencies, density, pilot_hz)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
