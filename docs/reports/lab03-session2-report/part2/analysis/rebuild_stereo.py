"""Rebuild the MPX and stereo spectra from the supplied cabled WFM capture."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
import numpy as np
from scipy import signal

matplotlib.use("Agg")
import matplotlib.pyplot as plt


IQ_RATE = 240_000
AUDIO_RATE = 48_000
DEVIATION_HZ = 75_000
SECONDS = 10
LR_GAIN = -2.1
IQ_DTYPE = np.dtype("<c8")


def spectrum(samples, rate, size):
    return signal.welch(
        samples, fs=rate, window="blackmanharris", nperseg=size,
        noverlap=size // 2, detrend="constant", scaling="density",
    )


def db_power(power):
    return 10 * np.log10(np.maximum(power, np.finfo(np.float32).tiny))


def frequency_peak(frequencies, density, nominal_hz):
    indices = np.flatnonzero(np.abs(frequencies - nominal_hz) <= 100)
    peak = indices[np.argmax(density[indices])]
    a, b, c = db_power(density[peak - 1:peak + 2])
    offset = (a - c) / (2 * (a - 2 * b + c))
    return float(frequencies[peak] + offset * (frequencies[1] - frequencies[0]))


def stereo_channels(mpx, pilot_hz):
    pilot_oscillator = np.exp(2j * np.pi * pilot_hz * np.arange(mpx.size) / IQ_RATE)
    pilot_lowpass = signal.butter(4, 20, fs=IQ_RATE, output="sos")
    pilot_envelope = signal.sosfiltfilt(pilot_lowpass, mpx * pilot_oscillator.conj())
    unit_pilot = pilot_oscillator * pilot_envelope / np.abs(pilot_envelope)
    reference_38k = -np.imag(unit_pilot ** 2)

    audio_filter = signal.firwin(301, 15_000, fs=IQ_RATE, window="hamming")
    summed = signal.resample_poly(mpx, 1, 5, window=audio_filter)
    difference = signal.resample_poly(abs(LR_GAIN) * mpx * reference_38k, 1, 5, window=audio_filter)
    # Exclude the transient at both ends of the offline pilot filter.
    trim = AUDIO_RATE // 5
    return (summed + difference)[trim:-trim], (summed - difference)[trim:-trim]


def tone_amplitudes(left, right, tone_hz):
    window = signal.windows.hann(left.size, sym=False)
    oscillator = np.exp(-2j * np.pi * tone_hz * np.arange(left.size) / AUDIO_RATE)
    kernel = (2 * window / window.sum()) * oscillator
    return float(abs(left @ kernel)), float(abs(right @ kernel))


def plot_spectra(path, mpx_f, mpx_p, audio_f, left_p, right_p):
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42})
    fig, (mpx, audio) = plt.subplots(2, 1, figsize=(8.1, 5.3), layout="constrained")
    blue, red, green = "#14517D", "#A33E35", "#387260"
    mpx.plot(mpx_f / 1000, db_power(mpx_p), color=blue, linewidth=0.85)
    mpx.axvspan(54.6, 59.4, color="#F3E4BD", alpha=0.65, linewidth=0)
    for location, label, y in [(1, "1 kHz", -25), (19, "19 kHz pilot", -35),
                               (37, "37", -46), (39, "39", -46), (57, "RDS band", -48)]:
        mpx.axvline(location, color=green, linewidth=0.7, linestyle=":")
        mpx.text(location, y, label, ha="left" if location == 1 else "center", color=green)
    mpx.set(xlim=(0, 65), ylim=(-117, -8), title="MPX from the 434 MHz cabled recording")
    mpx.set_xlabel("Baseband frequency (kHz)")

    audio.plot(audio_f / 1000, db_power(left_p), color=blue, linewidth=0.85, label="Left")
    audio.plot(audio_f / 1000, db_power(right_p), color=red, linewidth=0.85, label="Right")
    audio.axvline(1, color=green, linewidth=0.75, linestyle=":")
    audio.set(xlim=(0, 6), ylim=(-133, -7), title="Offline stereo reconstruction near the 1 kHz test tone")
    audio.set_xlabel("Audio frequency (kHz)")
    audio.legend(loc="upper right", frameon=False, ncol=2)
    for axis in (mpx, audio):
        axis.set_ylabel("PSD (dB/Hz)")
        axis.grid(axis="y", color="#DCE4E9", linewidth=0.65)
        axis.spines[["right", "top"]].set_visible(False)
    fig.savefig(path)
    plt.close(fig)


def main():
    project = Path(__file__).resolve().parents[1]
    default_recording = project / "data" / "Team-00_lab02_434000000_240000_20.7_20261125T095528.cf32"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path, nargs="?", default=default_recording)
    args = parser.parse_args()
    size = args.recording.stat().st_size
    samples_total, tail_bytes = divmod(size, IQ_DTYPE.itemsize)
    samples_used = IQ_RATE * SECONDS
    if tail_bytes or samples_total < samples_used:
        parser.error("Expected at least 10 seconds of whole complex64 samples at 240 kS/s.")
    iq = np.fromfile(args.recording, dtype=IQ_DTYPE, count=samples_used)
    if not np.all(np.isfinite(iq)):
        parser.error("The selected I/Q samples contain nonfinite values.")

    mpx = np.angle(iq[1:] * iq[:-1].conj()) * (IQ_RATE / (2 * np.pi * DEVIATION_HZ))
    fine_f, fine_p = spectrum(mpx, IQ_RATE, IQ_RATE)
    pilot_hz = frequency_peak(fine_f, fine_p, 19_000)
    tone_hz = frequency_peak(fine_f, fine_p, 1_000)
    left, right = stereo_channels(mpx, pilot_hz)
    left_tone, right_tone = tone_amplitudes(left, right, tone_hz)
    mpx_f, mpx_p = spectrum(mpx, IQ_RATE, 16_384)
    audio_f, left_p = spectrum(left, AUDIO_RATE, 8192)
    _, right_p = spectrum(right, AUDIO_RATE, 8192)

    with args.recording.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    summary = {
        "input_name": args.recording.name,
        "input_sha256": digest,
        "input_bytes": size,
        "iq_samples_in_recording": samples_total,
        "recording_duration_s": samples_total / IQ_RATE,
        "iq_sample_rate_hz": IQ_RATE,
        "iq_samples_used_from_start": samples_used,
        "trimmed_audio_duration_s": left.size / AUDIO_RATE,
        "audio_sample_rate_hz": AUDIO_RATE,
        "pilot_estimate_hz": pilot_hz,
        "test_tone_estimate_hz": tone_hz,
        "difference_lower_sideband_hz": frequency_peak(fine_f, fine_p, 37_000),
        "difference_upper_sideband_hz": frequency_peak(fine_f, fine_p, 39_000),
        "offline_lr_gain": LR_GAIN,
        "left_tone_amplitude_db_re_normalized_deviation": 20 * np.log10(left_tone),
        "right_tone_amplitude_db_re_normalized_deviation": 20 * np.log10(right_tone),
        "left_minus_right_db": 20 * np.log10(left_tone / right_tone),
    }
    (project / "data" / "offline_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for name, f, columns, header in [
        ("offline_mpx_psd.csv", mpx_f, [mpx_p], "frequency_hz,mpx_psd_linear_per_hz"),
        ("offline_audio_psd.csv", audio_f, [left_p, right_p], "frequency_hz,left_psd_linear_per_hz,right_psd_linear_per_hz"),
    ]:
        np.savetxt(project / "data" / name, np.column_stack([f, *columns]), fmt="%.10g",
                   delimiter=",", header=header, comments="")
    plot_spectra(project / "figures" / "offline_stereo_spectra.pdf", mpx_f, mpx_p, audio_f, left_p, right_p)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
