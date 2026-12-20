"""Run the optional stereo, emphasis, and FM detector experiments offline."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from matplotlib import pyplot as plt
from scipy import signal

from lab_inputs import (
    AUDIO_RATE, BLUE, DATA, DEVIATION_HZ, FIG, IQ_RATE, ORANGE, add_prior_code,
    capture_paths, db_power, discriminator, load_capture, write_csv,
)


TAU = 50e-6
LOOP_BW = 0.20
PHASE_LIMIT = 2 * np.pi * 100_000 / IQ_RATE
FM_SCALE = IQ_RATE / (2 * np.pi * DEVIATION_HZ)
AUDIO_TAPS = signal.firwin(401, 15_000, fs=IQ_RATE)


def pll_track(phase, loop_bw, freq_limit):
    """Use a type-II digital PLL with state in radians and radians per sample."""
    damping = math.sqrt(0.5)
    denominator = 1 + 2 * damping * loop_bw + loop_bw ** 2
    alpha = 4 * damping * loop_bw / denominator
    beta = 4 * loop_bw ** 2 / denominator
    angle, frequency = float(phase[0]), 0.0
    tracked = np.empty(len(phase))
    estimated = np.empty(len(phase))
    for i, sample_angle in enumerate(phase.tolist()):
        tracked[i], estimated[i] = angle, frequency
        error = (sample_angle - angle + math.pi) % (2 * math.pi) - math.pi
        frequency = max(-freq_limit, min(freq_limit, frequency + beta * error))
        angle = (angle + frequency + alpha * error + math.pi) % (2 * math.pi) - math.pi
    return tracked, estimated


def downsample_audio(mpx):
    return signal.resample_poly(mpx, 1, IQ_RATE // AUDIO_RATE, window=AUDIO_TAPS)


def emphasized_coefficients(fs, *, pre):
    """Use bilinear prewarping at the 50 us corner and a 32 kHz TX shelf."""
    corner = 1 / (2 * np.pi * TAU)
    w = 2 * fs * np.tan(np.pi * corner / fs)
    if pre:
        high = 2 * fs * np.tan(np.pi * 32_000 / fs)
        return signal.bilinear([1 / w, 1], [1 / high, 1], fs=fs)
    return signal.bilinear([1], [1 / w, 1], fs=fs)


def deemphasize(audio):
    return signal.lfilter(*emphasized_coefficients(AUDIO_RATE, pre=False), audio)


def tone_fit(audio, fs, tones):
    t = np.arange(len(audio)) / fs
    matrix = np.column_stack([component(2 * np.pi * tone * t)
                              for tone in tones for component in (np.cos, np.sin)]
                             + [np.ones(len(t))])
    coefficients = np.linalg.lstsq(matrix, audio, rcond=None)[0]
    amplitudes = np.hypot(coefficients[:-1:2], coefficients[1:-1:2])
    tone_power = float(np.sum(amplitudes ** 2) / 2)
    return amplitudes, float(db_power(tone_power / np.mean((audio - matrix @ coefficients) ** 2)))


def pilot_pll_stereo(mpx, pilot_hz):
    """Reference pilot-locked stereo decoder on the same recordings."""
    time = np.arange(mpx.size) / IQ_RATE
    carrier = np.exp(2j * np.pi * pilot_hz * time)
    baseband = signal.resample_poly(mpx / carrier, 1, 50)
    pilot_rate = IQ_RATE / 50
    lpf = signal.butter(4, 130, fs=pilot_rate, output="sos")
    pilot = signal.sosfilt(lpf, baseband)
    phase, _ = pll_track(np.angle(pilot), 0.025, 2 * np.pi * 60 / pilot_rate)
    phase = np.interp(time, np.arange(len(phase)) / pilot_rate, np.unwrap(phase))
    carrier_38 = -np.imag((carrier * np.exp(1j * phase)) ** 2)
    summed = downsample_audio(mpx)
    diff = downsample_audio(2.1 * mpx * carrier_38)
    trim = AUDIO_RATE // 5
    return (summed + diff)[trim:-trim], (summed - diff)[trim:-trim]


def compare_stereo(captures, stereo_channels):
    data = []
    for kind, pilot_hz in [("high", 19_000.0002), ("low", 19_000.0006)]:
        mpx = discriminator(load_capture(captures[kind], seconds=6))
        for algorithm, decoder in [
            ("Pilot phase estimator", stereo_channels), ("Pilot PLL reference", pilot_pll_stereo),
        ]:
            left, right = [deemphasize(channel)[AUDIO_RATE // 2:-AUDIO_RATE // 2]
                           for channel in decoder(mpx, pilot_hz)]
            al, quality_l = tone_fit(left, AUDIO_RATE, (1000, 2500))
            ar, quality_r = tone_fit(right, AUDIO_RATE, (1000, 2500))
            data.append({
                "capture": kind, "decoder": algorithm,
                "separation_left_1k_db": float(20 * np.log10(al[0] / ar[0])),
                "separation_right_2p5k_db": float(20 * np.log10(ar[1] / al[1])),
                "left_tones_to_residual_db": quality_l, "right_tones_to_residual_db": quality_r,
            })
    write_csv(DATA / "offline_stereo_receivers.csv", data)
    return data


def preemphasis_experiment(spectrum):
    t = np.arange(3 * IQ_RATE) / IQ_RATE
    drive = 0.12 * np.cos(2 * np.pi * 10_000 * t)
    rng = np.random.default_rng(20261125)
    unit_noise = (rng.standard_normal(t.size) + 1j * rng.standard_normal(t.size)) / np.sqrt(2)
    unit_noise /= np.sqrt(np.mean(abs(unit_noise) ** 2))
    rows = []
    plot_data = []
    for cnr in (24, 30, 36):
        noise = unit_noise * 10 ** (-cnr / 20)
        for apply_emphasis in (False, True):
            waveform = signal.lfilter(*emphasized_coefficients(IQ_RATE, pre=True), drive) if apply_emphasis else drive
            iq = np.exp(1j * np.cumsum(waveform, dtype=np.float64) / FM_SCALE)
            iq_noise = discriminator(iq + noise)
            iq_clean = discriminator(iq)
            if apply_emphasis:
                coeffs = emphasized_coefficients(IQ_RATE, pre=False)
                iq_noise = signal.lfilter(*coeffs, iq_noise)
                iq_clean = signal.lfilter(*coeffs, iq_clean)
            noisy = downsample_audio(iq_noise)[AUDIO_RATE // 4:-AUDIO_RATE // 4]
            clean = downsample_audio(iq_clean)[AUDIO_RATE // 4:-AUDIO_RATE // 4]
            snr = float(db_power(np.mean(clean ** 2) / np.mean((noisy - clean) ** 2)))
            rows.append({
                "input_cnr_db": cnr, "emphasis_pair": apply_emphasis, "audio_snr_db": snr,
                "peak_steady_tx_deviation_hz": float(np.max(abs(waveform[IQ_RATE // 4:])) * DEVIATION_HZ),
            })
            if cnr == 30:
                f, p = spectrum(noisy, AUDIO_RATE, 8192)
                plot_data.append((f, p, apply_emphasis))
    write_csv(DATA / "preemphasis_10k.csv", rows)
    fig, ax = plt.subplots(figsize=(8.0, 2.55), layout="constrained")
    for f, p, enabled in plot_data:
        ax.plot(f / 1000, db_power(p), color=ORANGE if enabled else BLUE, lw=0.88,
                label="TX pre-emphasis + RX de-emphasis" if enabled else "Both filters bypassed")
    ax.set(xlim=(0, 15), xlabel="Audio frequency (kHz)", ylabel="PSD (dB/Hz)", ylim=(-145, -23))
    ax.legend(loc="upper left", frameon=False, fontsize=8.5)
    ax.grid(axis="y", color="#DEE7EB", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "preemphasis_10k.pdf")
    plt.close(fig)
    f_corner = 1 / (2 * np.pi * TAU)
    theory_at_10k = 1 / np.sqrt(1 + (10_000 / f_corner) ** 2)
    t_audio = np.arange(AUDIO_RATE * 2) / AUDIO_RATE
    test = 0.12 * np.cos(2 * np.pi * 10_000 * t_audio)
    filtered = deemphasize(test)[AUDIO_RATE:]
    amp, _ = tone_fit(filtered, AUDIO_RATE, (10_000,))
    return {
        "awgn_seed": 20261125, "trials": rows, "reference_audio_corner_hz": f_corner,
        "deemphasis_10k_analog_amplitude": float(theory_at_10k),
        "deemphasis_10k_digital_amplitude": float(amp[0] / 0.12),
    }


def compare_detectors(captures, spectrum):
    iq = load_capture(captures["left_test"], seconds=4)
    discrete = discriminator(iq)
    _, frequency = pll_track(np.angle(iq), LOOP_BW, PHASE_LIMIT)
    pll = frequency * FM_SCALE
    rows = []
    for label, mpx in [("Quadrature discriminator", discrete), ("RF tracking PLL", pll)]:
        f, p = spectrum(mpx[IQ_RATE // 2:], IQ_RATE, IQ_RATE)
        levels = {}
        for fc in (1000, 19_000, 37_000, 39_000):
            k = np.flatnonzero(abs(f - fc) <= 4)
            peak = k[np.argmax(p[k])]
            levels[f"mpx_{fc}_peak_db_per_hz"] = float(db_power(p[peak]))
        audio = deemphasize(downsample_audio(mpx))[AUDIO_RATE // 2:-AUDIO_RATE // 2]
        amp, quality = tone_fit(audio, AUDIO_RATE, (1000,))
        rows.append({"detector": label, **levels, "mono_1k_amplitude": float(amp[0]),
                     "mono_sinad_db": quality})
    write_csv(DATA / "offline_detectors.csv", rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part2", type=Path, required=True)
    parser.add_argument("--part4", type=Path, required=True)
    args = parser.parse_args()
    add_prior_code(args.part2, args.part4)
    from rebuild_stereo import spectrum, stereo_channels

    captures = capture_paths(args.part2, args.part4)
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42})
    summary = {
        "stereo_comparison": compare_stereo(captures, stereo_channels),
        "emphasis": preemphasis_experiment(spectrum),
        "rf_pll_loop_bw_rad_per_sample": LOOP_BW,
        "rf_pll_limit_rad_per_sample": PHASE_LIMIT,
        "detector_comparison": compare_detectors(captures, spectrum),
    }
    (DATA / "fm_exercises.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
