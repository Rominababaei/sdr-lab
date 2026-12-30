"""Lab 05, part 5. NumPy and Matplotlib.
python qpsk_evm.py --model        # separate control simulation and results.csv
python qpsk_evm.py capture.cf32   # real recorder input, never synthesized

The CF32 input is the complex float stream BEFORE noise injection, phase
compensation and the RX filter, as in lab05_qpsk_sim.grc. Keep AGC and
the recorder at steady state. An arbitrary file origin can shift the index.
QPSK is assumed. A recording cannot determine the absolute bit mapping.
"""
import argparse
import csv
from pathlib import Path
import numpy as np

FS, SPS, SPAN, BETA = 1_000_000, 10, 11, 0.35
TIMING = [0.487487, 13.612788, 28.585159, 45.438145]
PHASE = [TIMING[0], 17.437866, 34.732931, 51.765936, 68.405552]
ANGLES = [0, 10, 20, 30, 40]

def rrc():
    n = SPAN*SPS//2
    t = np.arange(-n, n+1)/SPS
    # At beta=.35 and 10 samples per symbol, no singular +/-1/(4*beta).
    h = ((1-BETA)*np.sinc((1-BETA)*t) +
         4*BETA/np.pi*np.cos(np.pi*(1+BETA)*t))/(1-(4*BETA*t)**2)
    return h / h.sum()

def model(h):
    # IID QPSK control experiment. Not a capture or a replica of the PRBS.
    rng = np.random.default_rng(505)
    nb = 2*FS//SPS
    bits = rng.integers(0, 2, (nb + 4*SPAN, 2))
    symbols = ((2*bits[:,0]-1)+1j*(2*bits[:,1]-1))/np.sqrt(2)
    up = np.zeros(len(symbols)*SPS, complex)
    up[::SPS] = symbols
    shaped = np.convolve(up, 0.5*SPS*h)
    # Include TX group delay and the 20 sample channel delay. Keep steady state.
    cut = 2*SPAN*SPS - 20
    return shaped[cut:cut+2*FS].astype('<c8')

def measure(y, offset):
    z = y[offset::SPS]
    # Fourth moment phase estimate, ambiguous modulo 90 degrees.
    phi = np.angle(-np.mean(z**4))/4
    # Constant mean-magnitude normalization approximates settled AGC.
    z = z*np.exp(-1j*phi)/np.mean(abs(z))
    ref = (np.where(z.real>=0,1.,-1.)+1j*np.where(z.imag>=0,1.,-1.))/np.sqrt(2)
    evm = 100*np.sqrt(np.mean(abs(z-ref)**2)/np.mean(abs(ref)**2))
    return float(evm), float(np.degrees(phi)), z

def analyze(x,h):
    # Use valid output to exclude FIR edge effects. First retained causal
    # sample is at n=110. This retains the offset modulo SPS.
    y = np.convolve(x.astype(complex),h,mode='valid')
    y = y[:len(y)//SPS*SPS]
    runs = [measure(y,i) for i in range(SPS)]
    best = min(range(SPS),key=lambda i:runs[i][0])
    return best, runs

def reference(h,runs,best):
    g = SPS*np.convolve(h,h)
    c = len(g)//2
    symbol_taps = g[::SPS]
    sidelobes = np.delete(symbol_taps,SPAN)
    print('RRC-only ISI EVM (%):', 100*np.linalg.norm(sidelobes)/g[c])
    print('Energy fraction of +/-6 symbol taps:',2*g[c+6*SPS]**2/(sidelobes@sidelobes))
    for k in range(4):
        taps = g[k::SPS]
        print('Timing, main tap, sum of other absolute taps:',
              k, taps[SPAN], np.sum(abs(np.delete(taps,SPAN))))
    with open('results.csv','w',encoding='utf-8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['sweep','tau_samples','phase_deg','flowgraph_evm_pct',
                    'ber_reading','prediction_method','predicted_evm_pct',
                    'measured_minus_predicted_pp','absolute_relative_error_pct'])
        for k,e in enumerate(TIMING):
            pred = runs[(best+k)%SPS][0]
            w.writerow(['timing',k,0,f'{e:.6f}','0.000000','iid_QPSK_RRC_model',
                        f'{pred:.6f}',f'{e-pred:.6f}',f'{100*abs(e-pred)/pred:.6f}'])
        for deg,e in zip(ANGLES,PHASE):
            pred = 200*np.sin(np.deg2rad(deg)/2)
            w.writerow(['phase',0,deg,f'{e:.6f}','0.000000','ideal_rotation',
                        f'{pred:.6f}',f'{e-pred:.6f}',
                        f'{100*abs(e-pred)/pred:.6f}' if deg else ''])

def plot(runs,best,kind):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(9,4.2),layout='constrained')
    for ax,k in zip(axes,[0,2]):
        evm,_,z=runs[(best+k)%SPS]
        ax.scatter(z[:4096].real,z[:4096].imag,s=3,alpha=.55,color='#077979',linewidths=0)
        for i in (-1,1):
            for q in (-1,1):
                ax.scatter(i/np.sqrt(2),q/np.sqrt(2),color='#be500e',s=60,marker='+',zorder=3)
        ax.axhline(0,lw=.7,color='#8096a5')
        ax.axvline(0,lw=.7,color='#8096a5')
        ax.set(xlim=(-1.25,1.25),ylim=(-1.25,1.25),aspect='equal',
               xlabel='In-phase',ylabel='Quadrature',title=f'{kind}  |  Δτ = {k}  |  EVM = {evm:.4f}%')
        ax.spines[['top','right']].set_visible(False)
    fig.savefig(f'{kind.lower()}-iq.png',dpi=165)
    plt.close(fig)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--model', action='store_true')
    g.add_argument('capture',nargs='?',type=Path)
    args=p.parse_args()
    h=rrc()
    if args.model:
        x=model(h)
        kind='Model'
    else:
        if args.capture.stat().st_size%8:
            p.error('CF32 data must contain a whole number of complex samples.')
        x=np.fromfile(args.capture,dtype='<c8')
        kind='Capture'
    if len(x)<10000 or not np.all(np.isfinite(x)) or not np.any(x):
        p.error('Need at least 10000 finite, non-silent complex samples.')
    print(kind, 'samples:',len(x),'duration (s):',len(x)/FS,'level (dBFS):',
          10*np.log10(np.mean(abs(x.astype(complex))**2)))
    best,runs=analyze(x,h)
    print('Best file offset:',best,'residual rotation (deg):',runs[best][1])
    for k in range(SPS):
        value=runs[(best+k)%SPS][0]
        print(f'Delta tau {k}: {value:.6f}% EVM',end=' ')
        if k<len(TIMING):
            print(f'GUI {TIMING[k]:.6f}% | GUI - {kind}: {TIMING[k]-value:+.6f} pp')
        else:
            print()
    if args.model:
        reference(h,runs,best)
    plot(runs,best,kind)
