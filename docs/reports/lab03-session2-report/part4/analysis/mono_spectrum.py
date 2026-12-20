"""Verify the two audio tones in the weak capture for question 8."""

import csv

import numpy as np
from scipy import signal

from analyze_recordings import (
    COMMON_DURATION, COMMON_START, FM_REFERENCE_DEVIATION, IQ_DT, IQ_RATE, PROJECT,
)
from matplotlib import pyplot as plt


AUDIO_RATE = 48_000
TONE_HZ = (1000, 2500)


def mono_psd(path):
    iq = np.fromfile(path, dtype=IQ_DT)
    mpx = np.angle(iq[1:] * iq[:-1].conj()) * IQ_RATE / (2 * np.pi * FM_REFERENCE_DEVIATION)
    taps = signal.firwin(401, 15_000, fs=IQ_RATE)
    audio = signal.resample_poly(mpx, 1, IQ_RATE // AUDIO_RATE, window=taps)
    b, a = signal.bilinear([1.0], [50e-6, 1.0], fs=AUDIO_RATE)
    mono = signal.lfilter(b, a, audio)
    start = round(COMMON_START * AUDIO_RATE)
    stop = start + round(COMMON_DURATION * AUDIO_RATE)
    if len(mono) < stop:
        raise ValueError("The capture does not cover the requested 20 s interval.")
    frequency, psd = signal.welch(
        mono[start:stop], fs=AUDIO_RATE, window="blackmanharris",
        nperseg=AUDIO_RATE, noverlap=AUDIO_RATE // 2, scaling="density",
    )
    return frequency, 10 * np.log10(psd / np.max(psd))


def main():
    data = PROJECT / "data"
    with (data / "listed_recordings.csv").open(encoding="utf-8", newline="") as stream:
        capture = next(row for row in csv.DictReader(stream) if row["region"] == "below_transition")
    f, level = mono_psd(data / "recordings" / capture["recording_name"])
    band = (f >= 0) & (f <= 4000)
    np.savetxt(data / "mono_85_spectrum.csv", np.column_stack((f[band], level[band])),
               delimiter=",", header="frequency_hz,relative_psd_db", comments="", fmt=["%d", "%.6f"])
    plt.rcParams.update({"font.size": 10.5, "pdf.fonttype": 42})
    fig, axis = plt.subplots(figsize=(8.55, 3.2), layout="constrained")
    axis.plot(f[band] / 1000, level[band], linewidth=0.8, color="#11597C")
    for target in TONE_HZ:
        candidates = np.flatnonzero(abs(f - target) <= 3)
        i = candidates[np.argmax(level[candidates])]
        peak_khz = f[i] / 1000
        axis.scatter(peak_khz, level[i], color="#A44E0B", s=28, zorder=5)
        axis.annotate(f"{peak_khz:.3f} kHz", (peak_khz, level[i]),
                      xytext=(8, -4), textcoords="offset points", va="center", color="#933D15")
        print(f"Tone at {f[i]:.0f} Hz: {level[i]:.2f} dB relative to the strongest spectral peak")
    axis.set(xlabel="Mono audio frequency (kHz)", ylabel="Relative PSD (dB)",
             xlim=(0, 4), ylim=(-105, 6))
    axis.grid(axis="y", color="#DCE4E9", linewidth=0.65)
    axis.spines[["right", "top"]].set_visible(False)
    fig.savefig(PROJECT / "figures" / "mono_85_spectrum.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
