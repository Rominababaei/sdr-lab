"""Verify the supplementary FM simulations and run the offline demodulators."""

import argparse
import csv
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 240_000
TONE_HZ = 1000
DEVIATION_HZ = 5000
LOOP_BANDWIDTH = 0.3
SENSITIVITY = 2 * np.pi * DEVIATION_HZ / SAMPLE_RATE
FREQUENCY_LIMIT = 1.5 * SENSITIVITY


def read_table(filename):
    with (ROOT / "data" / filename).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def synthetic_fm():
    time = np.arange(SAMPLE_RATE // 10) / SAMPLE_RATE
    phase = np.cumsum(SENSITIVITY * np.cos(2 * np.pi * TONE_HZ * time))
    return np.exp(1j * phase).astype(np.complex64)


def demodulate(samples):
    quad = np.r_[0.0, np.angle(samples[1:] * samples[:-1].conj()) / SENSITIVITY]

    damping = 1 / np.sqrt(2)
    denominator = 1 + 2 * damping * LOOP_BANDWIDTH + LOOP_BANDWIDTH ** 2
    alpha = 4 * damping * LOOP_BANDWIDTH / denominator
    beta = 4 * LOOP_BANDWIDTH ** 2 / denominator
    phase = frequency = 0.0
    pll = np.empty(samples.size)
    for index, observed_phase in enumerate(np.angle(samples).astype(float)):
        pll[index] = frequency / SENSITIVITY
        error = (observed_phase - phase + np.pi) % (2 * np.pi) - np.pi
        frequency += beta * error
        phase = (phase + frequency + alpha * error + np.pi) % (2 * np.pi) - np.pi
        frequency = min(max(frequency, -FREQUENCY_LIMIT), FREQUENCY_LIMIT)
    return quad, pll


def gnuradio_demodulate(samples):
    from gnuradio import analog, blocks, gr

    graph = gr.top_block()
    source = blocks.vector_source_c(samples.tolist(), False)
    quad = analog.quadrature_demod_cf(1 / SENSITIVITY)
    pll = analog.pll_freqdet_cf(LOOP_BANDWIDTH, FREQUENCY_LIMIT, -FREQUENCY_LIMIT)
    scale = blocks.multiply_const_ff(1 / SENSITIVITY)
    quad_result = blocks.vector_sink_f()
    pll_result = blocks.vector_sink_f()
    graph.connect(source, quad, quad_result)
    graph.connect(source, pll, scale, pll_result)
    graph.run()
    return np.asarray(quad_result.data()), np.asarray(pll_result.data())


def report_tone(label, output):
    skip = SAMPLE_RATE // 100
    time = np.arange(skip, output.size) / SAMPLE_RATE
    phase = 2 * np.pi * TONE_HZ * time
    design = np.column_stack((np.ones(time.size), np.cos(phase), np.sin(phase)))
    _, cosine, sine = np.linalg.lstsq(design, output[skip:], rcond=None)[0]
    rms = np.sqrt(np.mean(output[skip:] ** 2))
    print(f"{label}: amplitude={np.hypot(cosine, sine):.6f}, RMS={rms:.6f}, "
          f"phase={np.degrees(np.arctan2(-sine, cosine)):+.4f} deg")


def plot_results():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#90a0aa",
    })
    blue, teal, grid = "#245c91", "#146e65", "#dce6eb"
    figures = ROOT / "figures"
    figures.mkdir(exist_ok=True)
    snr = read_table("snr_simulation.csv")
    tone = float(snr[0]["tone_hz"])
    tau = float(snr[0]["tau_s"])
    frequencies = np.geomspace(250, 15000, 512)
    gain = 10 * np.log10(1 + (2 * np.pi * tau * frequencies) ** 2)
    at_tone = 10 * np.log10(1 + (2 * np.pi * tau * tone) ** 2)
    figure, axis = plt.subplots(figsize=(8.4, 2.45), layout="constrained")
    axis.semilogx(frequencies / 1000, gain, color=blue, linewidth=1.6, label="Pre-emphasis")
    axis.semilogx(frequencies / 1000, -gain, color=teal, linewidth=1.6, label="De-emphasis")
    axis.axvline(tone / 1000, color="#8c9ba6", linestyle="--", linewidth=0.9)
    axis.scatter([tone / 1000] * 2, [at_tone, -at_tone], color=[blue, teal], zorder=3)
    axis.set(xlabel="Audio frequency (kHz)", ylabel="Magnitude response (dB)",
             xlim=(0.25, 16), ylim=(-20, 20))
    axis.set_xticks([0.25, 0.5, 1, 2, 5, 10, 15], labels=["0.25", "0.5", "1", "2", "5", "10", "15"])
    axis.minorticks_off()
    axis.grid(axis="y", color=grid)
    axis.legend(loc="upper left", frameon=False, ncols=2, fontsize=9)
    figure.savefig(figures / "emphasis_response.pdf")
    plt.close(figure)

    samples = read_table("detector_samples.csv")
    indexes = [int(row["sample"]) for row in samples]
    figure, axis = plt.subplots(figsize=(8.4, 2.45), layout="constrained")
    axis.axhline(1, color="#8c9ba6", linestyle="--", linewidth=0.9)
    for key, label, color in (("quadrature", "Quadrature Demod", blue), ("pll", "PLL", teal)):
        axis.plot(indexes, [float(row[key]) for row in samples], "o-", color=color,
                  label=label, linewidth=1.55)
    axis.set(xlabel="Index in the supplied six-sample excerpt", ylabel="Normalized output",
             xticks=indexes, ylim=(0.925, 1.085))
    axis.grid(axis="y", color=grid)
    axis.legend(loc="upper center", frameon=False, ncols=2, fontsize=9)
    figure.savefig(figures / "detector_samples.pdf")
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iq", type=Path, help="Optional input CF32 at 240 kS/s with a 1 kHz tone")
    parser.add_argument("--gnuradio", action="store_true", help="Run both GNU Radio blocks on the same input")
    parser.add_argument("--plots", action="store_true", help="Regenerate the two report figures")
    args = parser.parse_args()
    samples = np.fromfile(args.iq, dtype="<c8") if args.iq else synthetic_fm()
    if samples.size < SAMPLE_RATE // 50 or not np.isfinite(samples).all():
        parser.error("Provide at least 20 ms of finite complex float32 samples.")
    snr = read_table("snr_simulation.csv")
    measured = float(snr[1]["output_snr_db"]) - float(snr[0]["output_snr_db"])
    analytic = 10 * np.log10(1 + (2 * np.pi * float(snr[0]["tone_hz"]) * float(snr[0]["tau_s"])) ** 2)
    print(f"SNR gain from simulation table: {measured:.2f} dB; narrowband prediction: {analytic:.4f} dB")
    for label, output in zip(("Python Quadrature", "Python PLL"), demodulate(samples)):
        report_tone(label, output)
    if args.gnuradio:
        try:
            results = gnuradio_demodulate(samples)
        except ModuleNotFoundError:
            parser.error("GNU Radio Python modules are needed for --gnuradio.")
        for label, output in zip(("GNU Radio Quadrature", "GNU Radio PLL"), results):
            report_tone(label, output)
    if args.plots:
        plot_results()


if __name__ == "__main__":
    main()
