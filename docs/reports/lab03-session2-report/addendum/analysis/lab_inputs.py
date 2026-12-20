"""Use the original input captures and DSP helpers from the previously delivered ZIPs."""

import csv
import json
import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FIG = ROOT / "figures"
IQ_RATE, AUDIO_RATE, DEVIATION_HZ = 240_000, 48_000, 75_000
BLUE, ORANGE = "#14567C", "#A34D24"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def add_prior_code(part2, part4):
    for folder, module in ((part2, "rebuild_stereo.py"), (part4, "analyze_recordings.py")):
        code = folder.resolve() / "analysis"
        if not (code / module).is_file():
            raise FileNotFoundError(f"Expected the original extracted report at {folder}")
        sys.path.append(str(code))


def capture_paths(part2, part4):
    stereo_data = part2 / "data"
    rds_data = part4 / "data"
    summary = read_json(stereo_data / "offline_summary.json")
    names = {row["region"]: row["recording_name"] for row in read_csv(rds_data / "listed_recordings.csv")}
    return {
        "left_test": stereo_data / summary["input_name"],
        "high": rds_data / "recordings" / names["above_transition"],
        "low": rds_data / "recordings" / names["below_transition"],
    }


def load_capture(path, seconds=None):
    count = -1 if seconds is None else round(seconds * IQ_RATE)
    iq = np.fromfile(path, dtype="<c8", count=count)
    if not np.isfinite(iq).all() or (count != -1 and iq.size != count):
        raise ValueError(f"Invalid or incomplete I/Q samples in {path.name}.")
    return iq


def discriminator(iq):
    return np.angle(iq[1:] * iq[:-1].conj()) * IQ_RATE / (2 * np.pi * DEVIATION_HZ)


def db_power(values):
    return 10 * np.log10(np.maximum(values, np.finfo(float).tiny))
