"""Calculate CNR and plot the confirmed RDS group error measurements."""

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROJECT = Path(__file__).resolve().parents[1]
TARGET_GER = 50.0


def cnr_db(p_on_dbfs, p_off_dbfs):
    difference = p_on_dbfs - p_off_dbfs
    if difference <= 0:
        raise ValueError("CNR requires the measured on power to exceed the off power.")
    return 10 * math.log10(math.expm1(math.log(10) * difference / 10))


def interpolate_crossing(rows):
    for first, last in zip(rows, rows[1:]):
        e1, e2 = first["ger_manual_percent"], last["ger_manual_percent"]
        if e1 != e2 and min(e1, e2) <= TARGET_GER <= max(e1, e2):
            c1, c2 = first["cnr_db"], last["cnr_db"]
            fraction = (TARGET_GER - e1) / (e2 - e1)
            return {
                "cnr_50_db": c1 + fraction * (c2 - c1),
                "bracket_cnr_db": [c1, c2],
                "bracket_tx_atten_db": [int(first["tx_atten_db"]), int(last["tx_atten_db"])],
                "half_bracket_width_db": (c2 - c1) / 2,
            }
    raise ValueError("The measured data do not bracket 50% group error.")


def predict_threshold(cnr_50, context):
    base_gain = context["rds_gain_assigned_to_team"]
    other_gain = context["other_team_gain"]
    ratio = other_gain / base_gain
    change_db = -20 * math.log10(ratio)
    return {
        "gain_a": base_gain,
        "gain_b": other_gain,
        "power_ratio_b_to_a": ratio ** 2,
        "predicted_shift_db": change_db,
        "predicted_cnr_50_b_db": cnr_50 + change_db,
        "hypothetical_cnr_50_b_db": context["other_team_hypothetical_cnr_50_db"],
        "hypothetical_shift_db": round(context["other_team_hypothetical_cnr_50_db"] - cnr_50, 2),
        "hypothetical_minus_prediction_db": round(context["other_team_hypothetical_cnr_50_db"] - (cnr_50 + change_db), 2),
        "measured_cnr_50_b_db": context["other_team_measured_cnr_50_db"],
    }


def compare_attenuation(rows, destination):
    """Compare successive measured signal power ratios with the nominal attenuator."""
    steps = sorted(rows, key=lambda row: float(row["tx_atten_db"]))
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["from_db", "to_db", "predicted_ratio", "measured_ratio",
                         "relative_error_percent", "residual_db"])
        for first, last in zip(steps, steps[1:]):
            start = float(first["tx_atten_db"])
            stop = float(last["tx_atten_db"])
            change = last["cnr_db"] - first["cnr_db"]
            theory = 10 ** ((start - stop) / 10)
            measured = 10 ** (change / 10)
            writer.writerow([start, stop, theory, measured, 100 * abs(measured / theory - 1),
                             change + stop - start])


def plot_results(rows, estimates, crossing):
    plt.rcParams.update({"font.size": 10.5, "pdf.fonttype": 42})
    figure, axis = plt.subplots(figsize=(8.5, 3.65), layout="constrained")
    cnrs = [row["cnr_db"] for row in rows]
    group_errors = [row["ger_manual_percent"] for row in rows]
    cnr_50 = crossing["cnr_50_db"]
    axis.plot(cnrs, group_errors, color="#0D567D", marker="o", markersize=5,
              markerfacecolor="white", linewidth=1.5, label="Measured steps")
    axis.scatter([row["cnr_db"] for row in estimates],
                 [row["ger_manual_percent"] for row in estimates],
                 marker="D", s=43, color="#A44E0B", edgecolor="white", linewidth=0.8,
                 zorder=6, label="84 dB step (estimate)")
    axis.legend(loc="upper right", frameon=False, fontsize=9.5)
    axis.hlines(TARGET_GER, 13, cnr_50, color="#7E8E95", linewidth=0.9, linestyle=":")
    axis.vlines(cnr_50, 0, TARGET_GER, color="#7E8E95", linewidth=0.9, linestyle=":")
    axis.scatter(cnr_50, TARGET_GER, color="#A04725", s=28, zorder=5)
    axis.annotate(f"50% at {cnr_50:.2f} dB", xy=(cnr_50, TARGET_GER), xytext=(19.15, 65),
                  color="#A04725", arrowprops={"arrowstyle": "-", "color": "#A04725"})
    axis.set(xlim=(13, 30), ylim=(-4, 106), xlabel="CNR (dB)", ylabel="RDS group error rate (%)")
    axis.grid(axis="y", color="#DCE4E9", linewidth=0.65)
    axis.spines[["right", "top"]].set_visible(False)
    output = PROJECT / "figures" / "rds_ger_vs_cnr.pdf"
    figure.savefig(output)
    plt.close(figure)


def main():
    data = PROJECT / "data"
    context = json.loads((data / "measurement_context.json").read_text(encoding="utf-8"))
    p_off = context["p_off_dbfs"]
    with (data / "measurements_as_reported.csv").open(encoding="utf-8", newline="") as stream:
        readings = list(csv.DictReader(stream))

    for row in readings:
        groups = float(row["groups_per_5s_as_reported"])
        nominal = context["groups_per_window_manual_reference"]
        row["ger_manual_percent"] = round(100 * (1 - groups / nominal), 2)
        row["groups_in_15s_derived"] = ""
        if row["source"] == "measured":
            row["groups_in_15s_derived"] = round(groups * context["windows_per_measured_step"])
        elif row["tx_atten_db"] == "84":
            counts = context["hypothetical_window_counts_84_db"]
            assert len(counts) == 3 and sum(counts) / len(counts) == groups
            row["groups_in_15s_derived"] = sum(counts)
        row["ger_percent"] = float(row["ger_percent"])
        row["cnr_db"] = cnr_db(float(row["p_on_dbfs"]), p_off)

    with (data / "rds_cnr_results.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(readings[0]))
        writer.writeheader()
        for row in readings:
            writer.writerow({**row, "cnr_db": f"{row['cnr_db']:.9f}"})

    measured = [row for row in readings if row["source"] == "measured"]
    estimates = [row for row in readings if row["source"] == "estimated"]
    ordered = sorted(measured, key=lambda row: row["cnr_db"])
    crossing = interpolate_crossing(ordered)
    compare_attenuation(measured, data / "power_ratio_check.csv")
    summary = {
        "p_off_linear_ref_full_scale": 10 ** (p_off / 10),
        "target_group_error_percent": TARGET_GER,
        "crossing": crossing,
        "team_comparison": predict_threshold(crossing["cnr_50_db"], context),
        "excluded_estimated_steps_db": [int(row["tx_atten_db"]) for row in estimates],
    }
    (data / "rds_thresholds.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    plot_results(ordered, estimates, crossing)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
