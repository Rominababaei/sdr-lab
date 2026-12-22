"""Run: python analyze_bpsk.py bakh1.cf32  (NumPy and Matplotlib)"""
from pathlib import Path
import sys
import numpy as np
import matplotlib.pyplot as plt

x = np.fromfile(sys.argv[1], dtype='<c8').astype(np.complex128)
fs, sps, alpha, span = 1_000_000, 10, 0.35, 11
phase = np.angle(np.mean(x**2)) / 2  # BPSK axis, modulo pi
print('Samples, seconds, dBFS, degrees:', len(x), len(x)/fs,
      10*np.log10(np.mean(abs(x)**2)), np.degrees(phase))
# RRC impulse response. This grid does not contain +/-1/(4*alpha).
t = np.arange(-span*sps//2, span*sps//2+1) / sps
h = ((1-alpha)*np.sinc((1-alpha)*t) + 4*alpha/np.pi *
     np.cos(np.pi*(1+alpha)*t))/(1-(4*alpha*t)**2)
h /= h.sum()
# Keep the causal delay. Drop one complete filter length minus one.
y = np.convolve((x*np.exp(-1j*phase)).real, h, mode='valid')
rows = y[:len(y)//sps*sps].reshape(-1,sps)
# Normalize by the mean absolute amplitude at the tightest BPSK clusters.
scale = np.abs(rows).mean(axis=0).max()
z = rows / scale
err = 100*np.sqrt(np.mean((abs(z)-1)**2, axis=0))
best = int(err.argmin())
print('Offset, RMS distance to nearest BPSK point (%)')
for i, e in enumerate(err):
    print(i, round(e,4))
print('Minimum at file offset:', best)
# Use the GUI optimum as the origin in case the recording starts mid-symbol.
err = np.roll(err, -best)
fig, ax = plt.subplots(figsize=(8,3.1), layout='constrained')
ax.plot(range(sps), err, 'o-', lw=2, color='#08797a')
ax.set(xticks=range(sps), xlabel=r'Sampling index $\tau$',
       ylabel='RMS distance (%)', ylim=(-3, max(err)*1.19))
ax.grid(axis='y', color='#dae4e9')
ax.spines[['top','right']].set_visible(False)
for i in [0,5,9]:
    ax.annotate(f'{err[i]:.2f}%', (i,err[i]), xytext=(0,10),
                textcoords='offset points', ha='center',color='#12273b')
fig.savefig(Path('timing.png'), dpi=160)
