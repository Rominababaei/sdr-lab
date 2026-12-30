"""Reconstruct the QPSK constellation from a recorded GNU Radio CF32 file.

Dependencies: numpy, scipy, matplotlib.
Example:
    python lab05_part05_evm_from_iq.py bakhsh5_az5.cf32
The receiver matches lab05_qpsk_sim.grc: 1 MS/s, 10 samples/symbol,
RRC with alpha=0.35 and span=11, and AGC with rate=0.001.
No reference bits are needed for decision-directed EVM.
"""
import argparse
from pathlib import Path
import numpy as np
from scipy.signal import lfilter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FS = 1_000_000
SPS = 10
ALPHA = 0.35
SPAN = 11
AGC_RATE = 1e-3
WARMUP = 10_000  # symbols; omit matched-filter and AGC startup


def rrc_taps(alpha=ALPHA, sps=SPS, span=SPAN):
    """Unit DC gain root-raised-cosine impulse response."""
    t = np.arange(-(span * sps) // 2, span * sps // 2 + 1) / sps
    h = np.empty(t.shape)
    at_zero = np.isclose(t, 0)
    at_singularity = np.isclose(np.abs(4 * alpha * t), 1)
    normal = ~(at_zero | at_singularity)
    tn = t[normal]
    h[normal] = (
        np.sin(np.pi * tn * (1 - alpha))
        + 4 * alpha * tn * np.cos(np.pi * tn * (1 + alpha))
    ) / (np.pi * tn * (1 - (4 * alpha * tn) ** 2))
    h[at_zero] = 1 - alpha + 4 * alpha / np.pi
    h[at_singularity] = alpha / np.sqrt(2) * (
        (1 + 2 / np.pi) * np.sin(np.pi / (4 * alpha))
        + (1 - 2 / np.pi) * np.cos(np.pi / (4 * alpha))
    )
    return h / h.sum()


def decision(z):
    """Nearest unit-amplitude QPSK point (45, 135, 225, 315 deg)."""
    return (np.where(z.real >= 0, 1, -1) +
            1j * np.where(z.imag >= 0, 1, -1)) / np.sqrt(2)


def agc(z):
    """GNU Radio-style gain adaptation; discard startup afterwards."""
    magnitude = np.abs(z)
    gains = np.empty(len(z))
    g = 1.0
    for i, mag in enumerate(magnitude):
        gains[i] = g
        g = min(65536.0, g + AGC_RATE * (1.0 - g * mag))
    return z * gains


def evm(z):
    return 100 * np.sqrt(np.mean(np.abs(z - decision(z)) ** 2))


def recover(filtered, tau, phase_rad):
    s = agc(filtered[tau::SPS] * np.exp(-1j * phase_rad))
    return s[WARMUP:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--output", type=Path,
                        default=Path("lab05_part05_constellation.png"))
    parser.add_argument("--clip", type=Path, help="optionally save the analyzed IQ prefix")
    args = parser.parse_args()
    size = args.input.stat().st_size
    if size % 8:
        raise ValueError("CF32 file size must be divisible by 8.")
    raw = np.fromfile(args.input, dtype="<c8",
                      count=min(int(args.seconds * FS), size // 8))
    if len(raw) < (WARMUP + 100) * SPS or not np.isfinite(raw).all():
        raise ValueError("Insufficient or invalid IQ samples.")
    if args.clip is not None:
        if args.clip.resolve() == args.input.resolve():
            raise ValueError("Refusing to overwrite the input recording.")
        raw.tofile(args.clip)
    filtered = lfilter(rrc_taps(), [1.0], raw)
    # Locate the best symbol clock phase using fourth-power QPSK carrier
    # phase estimation (modulo 90 degrees) and decision-directed EVM.
    candidates = []
    for tau in range(SPS):
        symbols = filtered[tau::SPS][WARMUP:]
        phase_rad = np.angle(-np.mean(symbols**4)) / 4
        recovered = recover(filtered, tau, phase_rad)
        candidates.append((evm(recovered), tau, phase_rad))
    best_evm, best_tau, phase = min(candidates)
    print(f"Recorded duration: {size / 8 / FS:.6f} s")
    print(f"Analyzed: {len(raw)} complex samples ({len(raw) / FS:.6f} s)")
    print(f"RX level: {10 * np.log10(np.mean(np.abs(raw.astype(complex))**2)):.6f} dBFS")
    print(f"Best sample offset: {best_tau}, carrier phase: {np.rad2deg(phase):.8f} deg (mod 90)")
    print("Timing sweep with the best phase held fixed:")
    settled = {}
    for tau in range(SPS):
        z = recover(filtered, tau, phase)
        settled[tau] = z
        print(f"  tau={tau}: {evm(z):.6f}%")
    print("Phase sweep with the best timing held fixed:")
    s = settled[best_tau]
    for degrees in (0, 10, 20, 30, 40):
        print(f"  phase error={degrees:2d} deg: {evm(s*np.exp(-1j*np.deg2rad(degrees))):.6f}%")
    print(f"Symbols after warmup: {len(s)}")
    err2 = np.abs(s - decision(s))**2
    rms_readings = 100 * np.sqrt(lfilter([1e-3], [1, -0.999], err2))
    print(f"GNU Radio-style smoothed EVM range (after settling): {np.min(rms_readings[10000:]):.6f}% to {np.max(rms_readings[10000:]):.6f}%")
    print(f"Long-run raw EVM: {best_evm:.6f}%")
    print(f"GUI reference EVM: 0.487487%; relative difference: {100*abs(best_evm-0.487487)/0.487487:.4f}%")

    # Actual captured samples, with two different sampling offsets.
    # All settled symbols contribute to EVM. A uniform subset is plotted.
    offsets = (best_tau, (best_tau + 2) % SPS)
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 5.3), layout="constrained")
    refs = np.exp(1j * np.deg2rad([45,135,225,315]))
    for ax, tau in zip(axes, offsets):
        z = settled[tau]
        idx = np.linspace(0, len(z)-1, min(len(z), 5000), dtype=int)
        ax.scatter(z[idx].real, z[idx].imag, s=6, c="#1768AC",
                   alpha=0.4, edgecolors="none", label="Recovered symbols")
        ax.scatter(refs.real, refs.imag, marker="+", s=110, c="#CE512A",
                   linewidths=1.5, label="Ideal points", zorder=5)
        ax.axhline(0, color="#8D98A4", lw=.7)
        ax.axvline(0, color="#8D98A4", lw=.7)
        ax.set_aspect("equal")
        ax.set(xlim=(-1.25,1.25), ylim=(-1.25,1.25),
               xlabel="In-phase (I)", ylabel="Quadrature (Q)")
        ax.set_xticks(np.arange(-1,1.1,.5))
        ax.set_yticks(np.arange(-1,1.1,.5))
        ax.grid(True, color="#E5E9ED", linewidth=.7)
        ax.set_axisbelow(True)
        ax.set_title(f"Sample offset {tau}  |  EVM {evm(z):.4f}%",
                     fontsize=13, fontweight="semibold", pad=12)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12),
                  fontsize=8, frameon=False, ncol=2)
    fig.suptitle("QPSK constellation reconstructed from recorded I/Q",
                 fontsize=16, fontweight="bold")
    fig.savefig(args.output, dpi=220, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
