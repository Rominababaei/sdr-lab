"""Calculate the extra comparison rows, RDS payload evidence and counting uncertainty."""

import argparse
import hashlib
import math
from pathlib import Path
from statistics import mean, stdev

import numpy as np

from lab_inputs import (
    DATA, IQ_RATE, add_prior_code, capture_paths, db_power, discriminator,
    load_capture, read_csv, read_json, write_csv, write_json,
)


GROUP_DURATION = 104 / 1187.5


def interval_median(frequency, psd, lower, upper):
    return np.median(psd[(frequency >= lower) & (frequency <= upper)])


def extract_mpx_metrics(captures, stereo):
    strong = discriminator(load_capture(captures["high"], 10))
    fine_f, fine_p = stereo.spectrum(strong, IQ_RATE, IQ_RATE)
    pilot = stereo.frequency_peak(fine_f, fine_p, 19_000)
    sidebands = [stereo.frequency_peak(fine_f, fine_p, tone) for tone in (37_000, 39_000)]
    sample_time = np.arange(IQ_RATE) / IQ_RATE
    kernel = 2 * np.exp(-2j * np.pi * pilot * sample_time) / IQ_RATE
    levels = [
        float(abs(strong[start:start + IQ_RATE] @ kernel))
        for start in range(0, strong.size - IQ_RATE + 1, IQ_RATE)
    ]

    f, psd = stereo.spectrum(strong, IQ_RATE, 16_384)
    floor = (interval_median(f, psd, 52_000, 54_200) + interval_median(f, psd, 59_900, 62_300)) / 2
    inside = (54_600 <= f) & (f <= 59_400)
    center = np.average(f[inside], weights=np.maximum(psd[inside] - floor, 0))

    weak = discriminator(load_capture(captures["low"], 10))
    f, psd = stereo.spectrum(weak, IQ_RATE, 16_384)
    at_1k = np.median(psd[((500 <= f) & (f <= 900)) | ((1100 <= f) & (f <= 1500))])
    at_57k = np.interp(57_000, [54_100, 59_900], [
        interval_median(f, psd, 53_800, 54_400),
        interval_median(f, psd, 59_600, 60_200),
    ])
    ratio = float(at_57k / at_1k)
    discrete = (math.sin(math.pi * 57_000 / IQ_RATE) / math.sin(math.pi * 1_000 / IQ_RATE)) ** 2
    return {
        "band_psd_bin_hz": IQ_RATE / 16_384,
        "difference_center_hz": sum(sidebands) / 2,
        "rds_centroid_hz": float(center),
        "pilot": {"amplitude": float(np.mean(levels)), "std_amplitude": float(np.std(levels, ddof=1)),
                  "number_of_1s_windows": len(levels)},
        "weak_noise_near_1k_db_per_hz": float(db_power(at_1k)),
        "weak_noise_near_57k_db_per_hz": float(db_power(at_57k)),
        "weak_noise_ratio_linear": ratio,
        "weak_noise_ratio_db": float(db_power(ratio)),
        "noise_model_continuous_ratio": 57 ** 2,
        "noise_model_discrete_ratio": discrete,
        "noise_model_discrete_relative_error_percent": 100 * abs(ratio / discrete - 1),
    }


def cable_payloads(part4, strong_path):
    data = part4 / "data"
    details = next(c for c in read_json(data / "offline_summary.json")["captures"]
                   if c["region_as_listed_by_group"] == "above_transition")
    with strong_path.open("rb") as file:
        assert hashlib.file_digest(file, "sha256").hexdigest() == details["raw_sha256"]
    groups = [r for r in read_csv(data / "offline_valid_groups.csv") if r["region"] == "above_transition"]
    first_start = float(groups[0]["completion_time_s"]) - GROUP_DURATION
    ps = {}
    text = {}
    segment_rows = []
    flag = None
    ps_time = None
    for row in groups:
        a, b, c, d = (int(row[field], 16)
                      for field in ("block_a_pi_hex", "block_b_hex", "block_c_hex", "block_d_hex"))
        if a != 0xD307:
            continue
        group = b >> 11
        time = float(row["completion_time_s"])
        if group in (0, 1) and ps_time is None:
            ps[b & 3] = d.to_bytes(2, "big")
            if len(ps) == 4:
                ps_time = time
        if group == 4:
            ab, address = (b >> 4) & 1, b & 15
            if ab != flag:
                text.clear()
                flag = ab
            payload = c.to_bytes(2, "big") + d.to_bytes(2, "big")
            text[address] = payload
            segment_rows.append({
                "end_time_s": f"{time:.6f}", "a_pi_hex": f"{a:04X}", "b_hex": f"{b:04X}",
                "c_hex": f"{c:04X}", "d_hex": f"{d:04X}", "ab_flag": ab, "segment": address,
                "payload_ascii": payload.decode("ascii", errors="replace"),
            })
    if ps_time is None or set(text) != set(range(16)):
        raise ValueError("The source groups do not contain the complete PS and RadioText.")
    write_csv(DATA / "radiotext_groups.csv", segment_rows)
    message = b"".join(text[segment] for segment in range(16))
    return {
        "messages_type_2a": len(segment_rows),
        "text": message.split(b"\r", 1)[0].decode("ascii").rstrip(),
        "ab_flag": flag,
        "ps": b"".join(ps[segment] for segment in range(4)).decode("ascii"),
        "ps_complete_s_from_capture_start": ps_time,
        "ps_elapsed_s_from_first_valid_group_start": ps_time - first_start,
        "ps_min_s": 4 * GROUP_DURATION,
        "extra_group_slots": round((ps_time - first_start) / GROUP_DURATION) - 4,
    }


def station_groups(recording, rds):
    mpx = discriminator(load_capture(recording))
    frequency = rds.estimate_pilot(mpx)
    _, times, values = rds.recover_groups(mpx, frequency)
    rows = [
        {"end_time_s": f"{t:.6f}", "a_pi_hex": f"{a:04X}", "b_hex": f"{b:04X}",
         "c_hex": f"{c:04X}", "d_hex": f"{d:04X}"}
        for t, (a, b, c, d) in zip(times, values, strict=True)
    ]
    if not rows:
        raise ValueError("No valid RDS groups in the supplied 90 MHz capture.")
    write_csv(DATA / "station90_valid_groups.csv", rows)
    return {"groups_passing_four_crc_checks": len(rows), "identifier": rows[0]["a_pi_hex"]}


def count_uncertainty(part4):
    data = part4 / "data"
    crossing = read_json(data / "rds_thresholds.json")["crossing"]
    per_step = {int(row["tx_atten_db"]): row for row in read_csv(data / "rds_cnr_results.csv")}
    steps = crossing["bracket_tx_atten_db"]
    e1, e2 = [float(per_step[step]["ger_manual_percent"]) for step in steps]
    c1, c2 = crossing["bracket_cnr_db"]
    groups_per_window = 57
    groups_per_step = 3 * groups_per_window
    weight = (50 - e1) / (e2 - e1)
    slope = abs((c2 - c1) / (e2 - e1))
    u1, u2 = [math.sqrt(e * (100 - e) / groups_per_step) for e in (e1, e2)]

    measurements = {int(row["tx_atten_db"]): row for row in read_csv(DATA / "rds_count_window_examples.csv")}
    measurements_by_step = []
    for step in steps:
        counts = [int(measurements[step][field]) for field in
                  ("window_1_groups", "window_2_groups", "window_3_groups")]
        average = mean(counts)
        group_count_std = stdev(counts)
        measurements_by_step.append({
            "tx_atten_db": step,
            "counts": counts,
            "mean_group_count": average,
            "group_error_percent": 100 * (1 - average / groups_per_window),
            "group_count_std": group_count_std,
            "group_error_se_percentage_points": 100 * group_count_std / (groups_per_window * math.sqrt(len(counts))),
        })
    s1, s2 = [row["group_error_se_percentage_points"] for row in measurements_by_step]
    return {
        "steps_tx_atten_db": steps,
        "nominal_groups_per_step": groups_per_step,
        "group_error_std_percentage_points": [u1, u2],
        "count_only_cnr_std_db": slope * math.hypot((1 - weight) * u1, weight * u2),
        "measured_window_counts": {
            "window_duration_s": 5,
            "rows": measurements_by_step,
            "count_only_cnr_std_db": slope * math.hypot((1 - weight) * s1, weight * s2),
        },
    }


def write_missing_comparison(mpx, payload, emphasis):
    values = [
        ("L-R center, strong cabled capture", "Hz", 38_000, mpx["difference_center_hz"]),
        ("RDS centroid, strong cabled capture", "Hz", 57_000, mpx["rds_centroid_hz"]),
        ("Pilot relative to full-scale deviation", "linear amplitude", 0.1, mpx["pilot"]["amplitude"]),
        ("50 us de-emphasis at 10 kHz", "linear amplitude",
         emphasis["deemphasis_10k_analog_amplitude"], emphasis["deemphasis_10k_digital_amplitude"]),
        ("PS completion time versus minimum", "s", payload["ps_min_s"],
         payload["ps_elapsed_s_from_first_valid_group_start"]),
        ("57 kHz / 1 kHz noise PSD ratio", "power ratio",
         mpx["noise_model_continuous_ratio"], mpx["weak_noise_ratio_linear"]),
    ]
    write_csv(DATA / "additional_prediction_rows.csv", [
        {"quantity": name, "unit": unit, "reference": theory, "observed": observation,
         "relative_difference_percent": 100 * abs(observation / theory - 1)}
        for name, unit, theory, observation in values
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part2", type=Path, required=True)
    parser.add_argument("--part4", type=Path, required=True)
    parser.add_argument("--station90", type=Path, required=True, help="The original 90 MHz .cf32 file")
    args = parser.parse_args()
    add_prior_code(args.part2, args.part4)
    import analyze_recordings as rds
    import rebuild_stereo as stereo

    captures = capture_paths(args.part2, args.part4)
    mpx = extract_mpx_metrics(captures, stereo)
    payload = cable_payloads(args.part4, captures["high"])
    write_missing_comparison(mpx, payload, read_json(DATA / "fm_exercises.json")["emphasis"])
    write_json(DATA / "additional_measurements.json", {
        "spectrum_comparisons": mpx, "cable_text": payload,
        "station_90_rds": station_groups(args.station90, rds),
        "counting_uncertainty": count_uncertainty(args.part4),
    })


if __name__ == "__main__":
    main()
