"""Lab 05, part 4. Run with Python 3, NumPy, SciPy and Matplotlib.
Input: the readings recorded in GNU Radio (below). No I/Q files needed.
Outputs: results.csv, comparison.webp. Simulation is independent of GNU Radio.
"""
from pathlib import Path
import csv
import numpy as np
from scipy.special import ndtr, ndtri, i0e
from scipy.optimize import brentq
from scipy.stats import ncx2

# Each entry is a post-descrambler reading times 100,000.
counts = np.array([[3601,3516,3501,3549,3635], [758,727,720,703,758],
                   [78,69,66,54,50], [3,0,3,6,0]])
N = 500_000
names = ['BPSK', 'ASK coherent', 'ASK envelope']
levels = [np.array([4,6,8,10]), np.array([8,10,12]), np.array([8,10,12])]
thresholds = [[0]*4, [.80,.85,.85], [.95,.95,.95]]
# Only five-window means were supplied for ASK.
means = [counts.sum(axis=1)/N, np.array([.017890,.002464,.000102]),
         np.array([.039750,.005940,.000296])]
def meter(p):
    # Odd parity among three independent channel errors.
    return 3*p - 6*p*p + 4*p**3

def theory(k, db):
    # Equal priors, Eb=1. In each dimension sigma^2=N0/2.
    gamma = 10.0**(db/10)
    if k == 0:
        return meter(ndtr(-np.sqrt(2*gamma)))
    if k == 1:
        return meter(ndtr(-np.sqrt(gamma)))
    # Envelope divided by sigma: central vs noncentral chi with 2 DOF.
    # Minimum-error boundary: I0(t*b) = exp(b^2/2), b=A/sigma.
    b = 2*np.sqrt(gamma)
    t = brentq(lambda u: np.log(i0e(u*b)) + u*b - b*b/2, 0, 2*b)
    return meter(0.5*(np.exp(-t*t/2) + ncx2.cdf(t*t, 2, b*b)))

def interval(r):
    # Approximate 95% Wilson score bounds on the METER scale.
    # An isolated bit error produces a cluster of three. Under iid input
    # errors, with m=1-2p, output parity signs have mean m^3 and covariance
    # m^4-m^6 at shifts 1,14,15 only. Thus the asymptotic variance inflation
    # is 1 + 6*m^4/(1+m^2+m^4) <= 3. Use 3 for a conservative approximation.
    # This does not account for gain drift, threshold selection or other ISI.
    z, n = ndtri(.975), N/3
    c = (r + z*z/(2*n))/(1+z*z/n)
    h = z*np.sqrt(r*(1-r)/n + z*z/(4*n*n))/(1+z*z/n)
    return c-h, c+h

def target(k):
    x, y, goal = levels[k], means[k], meter(.001)
    assert y[-1] < goal < y[0]
    required = np.interp(np.log(goal),np.log(y[::-1]),x[::-1])
    ideal = brentq(lambda db: theory(k,db)-goal,0,16)
    return required, ideal

def simulate(k, db, rng):
    # Decision-time AWGN experiment, 40 independent batches of 250k bits.
    # Approximate AGC by normalizing each batch to mean magnitude 1.
    # At intermediate integers, interpolate ONLY the ASK threshold.
    t = np.interp(db,levels[k],thresholds[k])
    sigma = np.sqrt(0.5/10**(db/10))
    hits, n = 0, 250_000
    for _ in range(40):
        bits = rng.integers(0,2,size=n+15,dtype=np.int8)
        if k == 0:
            obs = 2*bits-1 + sigma*rng.standard_normal(n+15)
        else:
            i = np.sqrt(2)*bits + sigma*rng.standard_normal(n+15)
            q = sigma*rng.standard_normal(n+15)
            amp = np.sqrt(i*i+q*q)
            obs = (i if k == 1 else amp)/amp.mean()
        e = (obs>t) != bits
        # Tap set for the received error stream, mask 0x4001 and len 14.
        hits += np.count_nonzero(e[15:] ^ e[14:-1] ^ e[:-15])
    return hits/(40*n)

def main():
    rng = np.random.default_rng(85104)
    sim = []
    for k,x in enumerate(levels):
        grid = np.arange(x[0],x[-1]+1)
        sim.append({int(db):simulate(k,db,rng) for db in grid})
    print('Theory and interpolated measurement at channel error 0.001')
    with Path('results.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['mode','EbN0_dB','threshold','meter_mean','post_errors',
                         'meter_CI95_low','meter_CI95_high','theory_meter',
                         'simulation_meter','gap_dB','reading1','reading2','reading3','reading4','reading5'])
        for k,x in enumerate(levels):
            print(names[k],target(k),'simulation:',sim[k])
            for j,db in enumerate(x):
                r=means[k][j]
                lo,hi=interval(r)
                gap=db-brentq(lambda z:theory(k,z)-r,0,18)
                raw=[f'{v/100000:.6f}' for v in counts[j]] if k==0 else ['']*5
                writer.writerow([names[k],db,f'{thresholds[k][j]:.2f}',f'{r:.6f}',round(N*r),
                                 f'{lo:.8f}',f'{hi:.8f}',f'{theory(k,db):.9f}',f'{sim[k][db]:.7f}',f'{gap:.5f}',*raw])
    plot(sim)

def plot(sim):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import LogLocator
    ink='#16334a'
    colors=['#1855a0','#007d73','#bc510c']
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'text.color':ink,
                         'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink})
    fig,ax=plt.subplots(figsize=(10.8,6.25))
    fig.subplots_adjust(left=.108,bottom=.14,right=.974,top=.855)
    ax.set_yscale('log')
    ax.set(xlim=(3.8,12.25),ylim=(6e-6,.080),xticks=range(4,13))
    ax.set_xlabel(r'$E_b/N_0$ (dB)',labelpad=7)
    ax.set_ylabel('BER reading after descrambling',labelpad=10)
    ax.grid(which='major',color='#dbe5ec',lw=.9)
    ax.yaxis.set_minor_locator(LogLocator(base=10,subs=(2,5)))
    ax.grid(which='minor',axis='y',color='#edf2f5',lw=.7)
    ax.tick_params(length=0,pad=6,which='both')
    for edge in ax.spines.values():edge.set_color('#ccd9e2')
    ax.axhline(meter(.001),color='#718493',lw=1.2,ls=(0,(4,3)))
    ax.text(4,.00365,'Target  0.002994',size=10,color='#415c72')
    for k,c in enumerate(colors):
        xs=levels[k]
        xx=np.linspace(xs[0],xs[-1],161)
        ax.plot(xx,[theory(k,t) for t in xx],c=c,linewidth=2.1,zorder=2)
        r=means[k]
        lo,hi=interval(r)
        ax.errorbar(xs,r,yerr=[r-lo,hi-r],fmt='o',ms=7.3,mfc=c,mec='white',mew=1.2,
                    ecolor=c,capsize=4,elinewidth=1.6,zorder=5)
        ax.plot(xs,r,'--',c=c,lw=1.25,dashes=(4,3),alpha=.82,zorder=3)
        ax.plot(list(sim[k]),list(sim[k].values()),'s',ms=11.4,mfc='none',mec=c,mew=1.45,zorder=6)
    legend=[Line2D([],[],lw=3,c=c,label=l) for c,l in zip(colors,names)]
    fig.legend(handles=legend,ncol=3,loc='upper center',bbox_to_anchor=(.54,.996),
               columnspacing=2.3,frameon=False,handlelength=1.7,fontsize=12)
    kinds=[Line2D([],[],color=ink,ls='-',lw=2,label='Theory'),
           Line2D([],[],color=ink,ls='--',lw=1.2,marker='o',ms=7,label='GNU Radio'),
           Line2D([],[],color=ink,ls='none',marker='s',mfc='none',mew=1.45,ms=9,label='Monte Carlo')]
    fig.legend(handles=kinds,ncol=3,loc='upper center',bbox_to_anchor=(.54,.934),
               columnspacing=2.1,frameon=False,handlelength=2.2,fontsize=11)
    fig.savefig('comparison.webp',dpi=165,pil_kwargs={'lossless':True})
    plt.close(fig)

if __name__ == '__main__':
    main()
