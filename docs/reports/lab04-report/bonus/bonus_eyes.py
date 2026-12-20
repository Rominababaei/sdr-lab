"""Generate illustrative matched-filter eye diagrams for bonus exercises 1 and 2.
Run with NumPy, SciPy and Matplotlib. Numeric table entries come from the
separate lab simulations. The random sequence here is for plotting only.
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np
from scipy.signal import upfirdn

SPS, SPAN, ALPHA = 10, 11, 0.35
OUT = Path(__file__).resolve().parent


def pulse():
    """Unit-energy RRC, sampled symmetrically at ten samples per symbol."""
    t = np.arange(-SPAN * SPS // 2, SPAN * SPS // 2 + 1) / SPS
    a = ALPHA
    z = t == 0
    singular = np.isclose(abs(4*a*t), 1)
    keep = ~(z | singular)
    v = t[keep]
    p = np.empty_like(t)
    p[keep] = (np.sin(np.pi*(1-a)*v) + 4*a*v*np.cos(np.pi*(1+a)*v)) / (
        np.pi*v*(1-(4*a*v)**2))
    p[z] = 1-a+4*a/np.pi
    u = np.pi/(4*a)
    p[singular] = a/np.sqrt(2)*((1+2/np.pi)*np.sin(u)+(1-2/np.pi)*np.cos(u))
    return p/np.linalg.norm(p)


def eye(symbols):
    h = pulse()
    tx = upfirdn(h, symbols, up=SPS)
    rx = np.convolve(tx, h[::-1].conj())
    centers = len(h)-1 + SPS*(2*SPAN + 2*np.arange(230))
    return rx[centers[:,None]+np.arange(-SPS, SPS+1)]


def compare(filename, panels):
    fig, axes = plt.subplots(1, 2, figsize=(9.6,3.75), layout="constrained")
    for ax, (label, data, levels, color) in zip(axes, panels):
        ax.set_title(label, color="#12273b", weight="bold", pad=10)
        ax.set_axisbelow(True)
        ax.grid(color="#dae5eb", lw=.7)
        ax.set(xlim=(-1,1), xticks=[-1,-.5,0,.5,1], yticks=levels,
               ylim=(-1.86*max(levels), 1.86*max(levels)))
        ax.plot(np.arange(-SPS, SPS+1)/SPS, data.T, color=color, lw=.85, alpha=.16)
        ax.axvline(0, color="#50667b",lw=1,ls="--")
        ax.plot(np.zeros(len(levels)),levels,"o",color="#12273b",ms=4,zorder=5)
        ax.tick_params(colors="#344c5d")
        for spine in ax.spines.values():
            spine.set_color("#c3d4df")
    fig.supxlabel("Time from decision instant (symbol periods)",color="#183f62",fontsize=10)
    fig.supylabel("Amplitude",color="#183f62",fontsize=10)
    fig.savefig(OUT / filename, dpi=190)
    plt.close(fig)


if __name__ == "__main__":
    rng = np.random.default_rng(20261220)
    two, four = [-1,1], [-3,-1,1,3]
    i = rng.choice(two, 600)
    q = rng.choice(two, 600)
    a = rng.choice(four, 600)
    compare("pam-eyes.png", [("BPSK", eye(i), two, "#00776f"),
                              ("4-PAM", eye(a), four, "#335e98")])
    # Unit magnitude per component for the same amplitude scale as BPSK.
    y = eye(i+1j*q)
    compare("qpsk-eyes.png", [("QPSK / I", y.real, two, "#00776f"),
                               ("QPSK / Q", y.imag, two, "#335e98")])
