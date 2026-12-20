"""Replay the same I/Q slices using GNU Radio 3.10+. Requires GNU Radio and NumPy."""

import argparse
import csv
import math
from pathlib import Path

import numpy as np
from gnuradio import analog, blocks, filter, gr
from gnuradio.fft import window


QUAD_RATE, AUDIO_RATE, DEV = 240_000, 48_000, 75_000
TAU, LOOP_BW = 50e-6, 0.20
CAPTURES = {
    "left_test": "Team-00_lab02_434000000_240000_20.7_20261125T095528.cf32",
    "high": "Team-00_lab02_434000000_240000_20.7_20261125T103510.cf32",
    "low": "Team-00_lab02_434000000_240000_20.7_20261125T103801.cf32",
}


def connect_lab_stereo(flow, source):
    mpx = analog.quadrature_demod_cf(QUAD_RATE / (2 * math.pi * DEV))
    taps = filter.firdes.complex_band_pass(1, QUAD_RATE, 18_980, 19_020, 1000, window.WIN_HAMMING, 6.76)
    pilot = filter.fir_filter_fcc(1, taps)
    pll = analog.pll_refout_cc(0.001, 2 * math.pi * 19_020 / QUAD_RATE,
                              2 * math.pi * 18_980 / QUAD_RATE)
    doubler, ref = blocks.multiply_vcc(1), blocks.complex_to_imag(1)
    delayed = blocks.delay(gr.sizeof_float, (len(taps) - 1) // 2)
    summed = filter.fir_filter_fff(5, filter.firdes.low_pass(1, QUAD_RATE, 15_000, 2000))
    mixer = blocks.multiply_vff(1)
    diff = filter.fir_filter_fff(5, filter.firdes.low_pass(-2.1, QUAD_RATE, 15_000, 2000))
    left, right = blocks.add_ff(1), blocks.sub_ff(1)
    deemph_l, deemph_r = analog.fm_deemph(AUDIO_RATE, TAU), analog.fm_deemph(AUDIO_RATE, TAU)
    flow.connect(source, mpx, pilot, pll, (doubler, 0))
    flow.connect(pll, (doubler, 1))
    flow.connect(doubler, ref, (mixer, 1))
    flow.connect(mpx, delayed, (mixer, 0))
    flow.connect(delayed, summed, (left, 0))
    flow.connect(summed, (right, 0))
    flow.connect(mixer, diff, (left, 1))
    flow.connect(diff, (right, 1))
    flow.connect(left, deemph_l)
    flow.connect(right, deemph_r)
    return (deemph_l, 0), (deemph_r, 0)


def fit(audio, tones):
    t = np.arange(audio.size) / AUDIO_RATE
    design = np.column_stack(
        [f(2 * np.pi * tone * t) for tone in tones for f in (np.cos, np.sin)] + [np.ones(t.size)]
    )
    coeffs = np.linalg.lstsq(design, audio, rcond=None)[0]
    amplitudes = np.hypot(coeffs[:-1:2], coeffs[1:-1:2])
    sinad = 10 * np.log10(np.sum(amplitudes ** 2) / (2 * np.mean((audio - design @ coeffs) ** 2)))
    return amplitudes, float(sinad)


def compare_stereo(path, capture):
    flow = gr.top_block("WBFM file replay")
    source = blocks.file_source(gr.sizeof_gr_complex, str(path), False)
    head = blocks.head(gr.sizeof_gr_complex, 6 * QUAD_RATE)
    flow.connect(source, head)
    official = analog.wfm_rcv_pll(QUAD_RATE, 5, TAU)
    flow.connect(head, official)
    outputs = [("WBFM Receive PLL", [(official, 0), (official, 1)]),
               ("Lab stereo path", connect_lab_stereo(flow, head))]
    sinks = []
    for name, connections in outputs:
        pair = [blocks.vector_sink_f() for _ in range(2)]
        for src, dst in zip(connections, pair, strict=True):
            flow.connect(src, dst)
        sinks.append((name, pair))
    flow.run()
    rows = []
    for name, pair in sinks:
        left, right = [np.asarray(sink.data())[AUDIO_RATE // 2:-AUDIO_RATE // 2] for sink in pair]
        al, sl = fit(left, (1000, 2500))
        ar, sr = fit(right, (1000, 2500))
        rows.append({
            "capture": capture, "receiver": name, "L_to_R_1k_db": 20 * np.log10(al[0] / ar[0]),
            "R_to_L_2p5k_db": 20 * np.log10(ar[1] / al[1]), "L_sinad_db": sl, "R_sinad_db": sr,
        })
    return rows


def replay_detectors(path, output):
    flow = gr.top_block("FM detector file replay")
    src = blocks.file_source(gr.sizeof_gr_complex, str(path), False)
    short = blocks.head(gr.sizeof_gr_complex, 4 * QUAD_RATE)
    quad = analog.quadrature_demod_cf(QUAD_RATE / (2 * math.pi * DEV))
    limit = 2 * math.pi * 100_000 / QUAD_RATE
    pll = analog.pll_freqdet_cf(LOOP_BW, limit, -limit)
    scale = blocks.multiply_const_ff(QUAD_RATE / (2 * math.pi * DEV))
    sinks = blocks.vector_sink_f(), blocks.vector_sink_f()
    flow.connect(src, short, quad, sinks[0])
    flow.connect(short, pll, scale, sinks[1])
    flow.run()
    for name, sink in zip(("quadrature", "rf_pll"), sinks, strict=True):
        np.asarray(sink.data(), dtype="<f4").tofile(output / f"gnuradio_{name}_mpx.f32")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = [row for label in ("high", "low")
            for row in compare_stereo(args.recordings / CAPTURES[label], label)]
    with (args.output / "gnuradio_stereo.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    replay_detectors(args.recordings / CAPTURES["left_test"], args.output)


if __name__ == "__main__":
    main()
