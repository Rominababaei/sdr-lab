"""Analyze all three original I/Q recordings and reproduce the offline RDS results."""

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import signal

from calculate_cnr import cnr_db
from matplotlib import pyplot as plt


PROJECT = Path(__file__).resolve().parents[1]
IQ_DT = np.dtype("<c8")
IQ_RATE = 240_000
RDS_RATE = 19_000
FM_REFERENCE_DEVIATION = 75_000
BITS_PER_GROUP = 104
BIT_RATE = 1187.5
COMMON_START = 0.1
COMMON_DURATION = 20.0
POWER_BIN_SECONDS = 0.02
REGION_LABEL = {
    "above_transition": "High-level capture",
    "transition": "Middle capture",
    "below_transition": "Low-level capture",
}
COLORS = ("#14567F", "#A35421", "#547541")

# RDS polynomial and offset words, independently applied as a 26-bit remainder.
# References: gr-rds decoder_impl.cc and https://patrick.lidstone.net/wiki/protocols/rds/#62-offset-words
CRC_POLYNOMIAL = 0x5B9
OFFSET_A, OFFSET_B, OFFSET_C, OFFSET_C_PRIME, OFFSET_D = 0x0FC, 0x198, 0x168, 0x350, 0x1B4


def spectrum(samples, fft_length):
    return signal.welch(
        samples, fs=IQ_RATE, window="blackmanharris", nperseg=fft_length,
        noverlap=fft_length // 2, detrend="constant", scaling="density",
    )


def estimate_pilot(mpx):
    frequency, psd = spectrum(mpx, IQ_RATE)
    nearby = np.flatnonzero(np.abs(frequency - 19_000) <= 25)
    peak = nearby[np.argmax(psd[nearby])]
    low, middle, high = 10 * np.log10(psd[peak - 1:peak + 2])
    return float(frequency[peak] + (low - high) / (2 * (low - 2 * middle + high)))


def matched_biphase(mpx, pilot_hz):
    time = np.arange(mpx.size) / IQ_RATE
    oscillator = np.exp(-2j * np.pi * 3 * pilot_hz * time)
    baseband = signal.resample_poly(mpx * oscillator, 19, 240)

    # Root-raised cosine with rolloff 1, sampled at eight points per half-bit.
    t = np.arange(-75, 76) / 8.0
    regular = ~np.isclose(np.abs(t), 0.25)
    rrc = np.ones(t.shape)
    rrc[regular] = 4 * np.cos(2 * np.pi * t[regular]) / (np.pi * (1 - 16 * t[regular] ** 2))
    taps = rrc[:-8] - rrc[8:]
    return signal.fftconvolve(baseband, taps, mode="same")


def crc_groups(bits):
    word_count = bits.size - 25
    words = np.zeros(word_count, dtype=np.uint32)
    for bit_position in range(26):
        words = (words << 1) | bits[bit_position:bit_position + word_count]

    remainders = words.copy()
    for bit_position in range(25, 9, -1):
        remainders ^= ((remainders >> bit_position) & 1) * (CRC_POLYNOMIAL << (bit_position - 10))

    n = word_count - 78
    # Bit 11 of the 16-bit B payload selects version B and offset C'.
    version_b = (words[26:26 + n] >> 21) & 1
    expected_c = np.where(version_b, OFFSET_C_PRIME, OFFSET_C)
    starts = np.flatnonzero(
        (remainders[:n] == OFFSET_A)
        & (remainders[26:26 + n] == OFFSET_B)
        & (remainders[52:52 + n] == expected_c)
        & (remainders[78:78 + n] == OFFSET_D)
    )
    payloads = words[starts[:, None] + np.array([0, 26, 52, 78])] >> 10
    return starts, payloads


def recover_groups(mpx, pilot_hz):
    filtered = matched_biphase(mpx, pilot_hz)
    sample_axis = np.arange(filtered.size)
    symbol_period = RDS_RATE * 16 / pilot_hz
    best = None
    for offset in np.arange(32) * symbol_period / 32:
        locations = offset + symbol_period * np.arange(int((filtered.size - offset) / symbol_period))
        locations = locations[(locations >= 0.01 * RDS_RATE) & (locations <= filtered.size - 0.02 * RDS_RATE)]
        symbols = np.interp(locations, sample_axis, filtered)
        phase = np.unwrap(np.angle(signal.fftconvolve(symbols ** 2, np.ones(201) / 201, mode="same"))) / 2
        decisions = (symbols * np.exp(-1j * phase)).real < 0
        bits = (decisions[1:] ^ decisions[:-1]).astype(np.uint32)
        starts, payloads = crc_groups(bits)
        # Bit j is decided at symbol j+1; the 104th bit of a group starting at j is at j+104.
        times = locations[starts + BITS_PER_GROUP] / RDS_RATE
        in_interval = (times >= COMMON_START) & (times < COMMON_START + COMMON_DURATION)
        score = (int(in_interval.sum()), float(np.mean(np.abs(symbols) ** 2)))
        if best is None or score > best[0]:
            best = (score, float(offset), times[in_interval], payloads[in_interval])
    return best[1:]


def station_metadata(payloads):
    if not payloads.size:
        return {"pi_values": [], "program_service": None}
    pi_values = Counter(int(a) for a in payloads[:, 0])
    main_pi = pi_values.most_common(1)[0][0]
    segments = [Counter() for _ in range(4)]
    for a, b, _, d in payloads:
        if a == main_pi and b >> 12 == 0:
            segments[int(b & 3)][int(d)] += 1
    name = None
    if all(segments):
        name = b"".join(votes.most_common(1)[0][0].to_bytes(2, "big") for votes in segments).decode("ascii", errors="replace")
    return {"pi_values": [{"pi_hex": f"{pi:04X}", "groups": count} for pi, count in pi_values.most_common()],
            "program_service": name}


def mean_band_power(frequency, psd, lower, upper):
    within = (frequency >= lower) & (frequency <= upper)
    return float(np.mean(psd[within], dtype=np.float64))


def analyze_recording(path, region, p_off):
    size = path.stat().st_size
    if size % IQ_DT.itemsize:
        raise ValueError(f"Incomplete complex64 sample in {path.name}.")
    iq = np.fromfile(path, dtype=IQ_DT)
    duration = iq.size / IQ_RATE
    if duration < COMMON_START + COMMON_DURATION + 0.02 or not np.isfinite(iq).all():
        raise ValueError(f"The capture is too short or has nonfinite samples: {path.name}.")

    power = np.abs(iq) ** 2
    p_on = 10 * math.log10(float(np.mean(power, dtype=np.float64)))
    bin_size = round(IQ_RATE * POWER_BIN_SECONDS)
    bin_count = power.size // bin_size
    power_bins = 10 * np.log10(np.mean(power[:bin_count * bin_size].reshape(bin_count, bin_size), axis=1, dtype=np.float64))
    time_bins = POWER_BIN_SECONDS * np.arange(bin_count)
    near_noise = power_bins <= p_off + 3

    mpx = np.angle(iq[1:] * iq[:-1].conj()) * (IQ_RATE / (2 * np.pi * FM_REFERENCE_DEVIATION))
    mpx_f, mpx_psd = spectrum(mpx, 16_384)
    rds_psd = mean_band_power(mpx_f, mpx_psd, 54_600, 59_400)
    lower_psd = mean_band_power(mpx_f, mpx_psd, 52_000, 54_200)
    upper_psd = mean_band_power(mpx_f, mpx_psd, 59_900, 62_300)
    contrast = 10 * math.log10(rds_psd / ((lower_psd + upper_psd) / 2))

    pilot_hz = estimate_pilot(mpx)
    phase_offset, group_times, payloads = recover_groups(mpx, pilot_hz)
    window_edges = COMMON_START + np.arange(5) * 5
    groups_per_window = np.histogram(group_times, bins=window_edges)[0]
    expected = BIT_RATE * COMMON_DURATION / BITS_PER_GROUP
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    summary = {
        "region_as_listed_by_group": region,
        "file_name": path.name,
        "raw_sha256": digest,
        "raw_bytes": size,
        "raw_complex_samples": int(iq.size),
        "raw_duration_s": duration,
        "p_on_full_capture_dbfs": p_on,
        "cnr_full_capture_db": cnr_db(p_on, p_off),
        "minimum_20ms_power_dbfs": float(power_bins.min()),
        "near_noise_20ms_bins": int(near_noise.sum()),
        "first_near_noise_bin_start_s": float(time_bins[near_noise][0]) if near_noise.any() else None,
        "last_near_noise_bin_end_s": float(time_bins[near_noise][-1] + POWER_BIN_SECONDS) if near_noise.any() else None,
        "rds_band_to_adjacent_psd_db": contrast,
        "pilot_frequency_hz": pilot_hz,
        "chosen_symbol_clock_offset_samples_at_19k": phase_offset,
        "valid_groups_in_common_interval": int(group_times.size),
        "groups_per_five_second_window": groups_per_window.tolist(),
        "nominal_group_deficit_percent": 100 * max(0, 1 - group_times.size / expected),
        **station_metadata(payloads),
    }
    return summary, time_bins, power_bins, mpx_f, mpx_psd, group_times, payloads


def export_results(results, p_off):
    data = PROJECT / "data"
    summary = {
        "iq_sample_rate_hz": IQ_RATE, "rds_sample_rate_hz": RDS_RATE,
        "measured_p_off_dbfs": p_off, "common_group_interval_start_s": COMMON_START,
        "common_group_interval_duration_s": COMMON_DURATION, "power_bin_duration_s": POWER_BIN_SECONDS,
        "group_acceptance": "All four CRCs valid; C or C-prime must agree with block B; no bit correction.",
        "captures": [item[0] for item in results],
    }
    (data / "offline_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for filename, header, index_x, index_value in [
        ("offline_power_timeline.csv", ("region", "time_start_s", "power_dbfs"), 1, 2),
        ("offline_mpx_spectra.csv", ("region", "frequency_hz", "psd_db_per_hz"), 3, 4),
    ]:
        with (data / filename).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            for item in results:
                region = item[0]["region_as_listed_by_group"]
                values = 10 * np.log10(item[index_value]) if index_value == 4 else item[index_value]
                writer.writerows((region, f"{x:.8f}", f"{value:.8f}") for x, value in zip(item[index_x], values, strict=True))

    with (data / "offline_valid_groups.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("region", "completion_time_s", "block_a_pi_hex", "block_b_hex", "block_c_hex", "block_d_hex"))
        for summary_item, *_, times, payloads in results:
            region = summary_item["region_as_listed_by_group"]
            for time, blocks in zip(times, payloads, strict=True):
                writer.writerow((region, f"{time:.6f}", *(f"{word:04X}" for word in blocks)))
    print(json.dumps(summary, indent=2))


def plot_results(results, p_off):
    plt.rcParams.update({"font.size": 10.0, "pdf.fonttype": 42})
    figure, (power, psd) = plt.subplots(1, 2, figsize=(8.55, 3.65), layout="constrained")
    for item, color in zip(results, COLORS, strict=True):
        summary, times, dbfs, frequencies, linear, *_ = item
        label = REGION_LABEL[summary["region_as_listed_by_group"]]
        power.plot(times, dbfs, color=color, linewidth=1.05, label=label)
        psd.plot(frequencies / 1000, 10 * np.log10(linear), color=color, linewidth=0.95)
    power.axhline(p_off, color="#7B8488", linewidth=0.8, linestyle=":", label="TX-off noise floor")
    psd.axvspan(54.6, 59.4, color="#F1E5C6", alpha=0.55, linewidth=0)
    psd.axvline(57, color="#7B8488", linewidth=0.75, linestyle=":")
    power.set(xlabel="Time from recording start (s)", ylabel="Channel power (dBFS)",
              xlim=(0, 21), ylim=(-81, -46), title="20 ms channel-power windows")
    psd.set(xlabel="MPX frequency (kHz)", ylabel="Normalized PSD (dB/Hz)",
            xlim=(51, 63), ylim=(-90, -61), title="MPX detail around the RDS band")
    handles, labels = power.get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=4, fontsize=8.5, frameon=False)
    for axis in (power, psd):
        axis.grid(axis="y", color="#DCE4E9", linewidth=0.65)
        axis.spines[["right", "top"]].set_visible(False)
    figure.savefig(PROJECT / "figures" / "offline_power_and_mpx.pdf")
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(7.85, 3.0), layout="constrained")
    x = np.arange(4)
    for index, (item, color) in enumerate(zip(results, COLORS, strict=True)):
        summary = item[0]
        counts = summary["groups_per_five_second_window"]
        label = REGION_LABEL[summary["region_as_listed_by_group"]]
        bars = axis.bar(x + 0.23 * (index - 1), counts, 0.21, color=color, label=label)
        axis.bar_label(bars, padding=3, fontsize=9)
    axis.axhline(5 * BIT_RATE / BITS_PER_GROUP, color="#7B8488", linewidth=0.8, linestyle=":")
    axis.set_xticks(x, ["0–5", "5–10", "10–15", "15–20"])
    axis.set(xlabel="Seconds from start of common analysis interval", ylabel="Groups passing all four CRCs",
             ylim=(0, 69))
    axis.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncols=3, frameon=False, fontsize=9)
    axis.grid(axis="y", color="#DCE4E9", linewidth=0.65, alpha=0.7)
    axis.set_axisbelow(True)
    axis.spines[["right", "top"]].set_visible(False)
    figure.savefig(PROJECT / "figures" / "offline_valid_groups.pdf")
    plt.close(figure)


def main():
    data = PROJECT / "data"
    p_off = json.loads((data / "measurement_context.json").read_text(encoding="utf-8"))["p_off_dbfs"]
    with (data / "listed_recordings.csv").open(encoding="utf-8", newline="") as stream:
        listings = list(csv.DictReader(stream))
    results = [analyze_recording(data / "recordings" / row["recording_name"], row["region"], p_off) for row in listings]
    export_results(results, p_off)
    plot_results(results, p_off)


if __name__ == "__main__":
    main()
