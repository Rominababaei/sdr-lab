"""Reproduce the section 1 measurements. Optional: plot MPX from recorded I/Q."""

import argparse
import csv
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
STATION_HZ = 90_000_000
FINE_TUNING_HZ = 160
SAMPLE_RATE_HZ = 240_000
DEVIATION_HZ = 75_000
LAB01_MEAN_PPM = 1.4013


def save_offset_plot(readings, mean, path):
    figure, ax = plt.subplots(figsize=(8.05, 2.55), layout='constrained')
    samples = np.arange(1, len(readings) + 1)
    ax.grid(axis='y', color='#dee6e9', linewidth=0.7)
    ax.set_axisbelow(True)
    ax.axhline(0, color='#61717a', linewidth=0.9)
    ax.axhline(mean, color='#0d766e', linestyle='--', linewidth=1.2,
               label=f'Mean: {mean:+.2f} Hz')
    ax.scatter(samples, readings, color='#1c4662', s=47, zorder=3)
    for sample, reading in zip(samples, readings):
        ax.annotate(f'{reading:+.2f}', (sample, reading),
                    xytext=(0, 8), textcoords='offset points',
                    ha='center', color='#172d3b', fontsize=9)
    ax.set(xlabel='Reading', ylabel='Carrier offset (Hz)',
           xticks=samples, xlim=(0.7, len(readings) + 0.3), ylim=(-145, 475))
    ax.spines[['top', 'right']].set_visible(False)
    ax.spines[['left', 'bottom']].set_color('#83939d')
    ax.legend(loc='upper right', frameon=False)
    figure.savefig(path)
    plt.close(figure)


def save_mpx_plot(iq_file, path):
    # The embedded recorder writes interleaved float32 I and Q after translation
    # and decimation. This plot uses that recorded stream as input.
    if iq_file.stat().st_size % np.dtype('<c8').itemsize:
        raise ValueError('The I/Q file size must be a multiple of 8 bytes.')
    iq = np.fromfile(iq_file, dtype='<c8')
    fft_size = 4096
    if iq.size < fft_size + 1:
        raise ValueError('The recording must contain at least 4097 I/Q samples.')
    discriminator_gain = SAMPLE_RATE_HZ / (2 * math.pi * DEVIATION_HZ)
    mpx = discriminator_gain * np.angle(iq[1:] * np.conjugate(iq[:-1]))
    mpx = mpx - np.mean(mpx)
    figure, ax = plt.subplots(figsize=(8.05, 3.0), layout='constrained')
    ax.psd(mpx, NFFT=fft_size, Fs=SAMPLE_RATE_HZ, noverlap=fft_size // 2,
           sides='onesided', color='#1c4662', linewidth=0.85)
    ax.axvline(19_000, color='#0d766e', linestyle='--', linewidth=1.0,
               label='19 kHz pilot frequency')
    ax.set(xlabel='Frequency (Hz)', ylabel='Relative PSD (dB/Hz)', xlim=(0, 65_000))
    ax.legend(loc='upper right', frameon=False)
    figure.savefig(path)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iq', type=Path, help='Optional original 240 kS/s cf32 recording')
    parser.add_argument('--output-dir', type=Path, default=PROJECT / 'figures')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    with (PROJECT / 'data' / 'measurements.csv').open(newline='', encoding='utf-8') as data:
        rows = list(csv.DictReader(data))
    offsets = [float(row['value']) for row in rows if row['measurement'] == 'carrier_offset']
    channel_powers = {row['condition']: float(row['value']) for row in rows
                      if row['measurement'] == 'channel_power'}
    on_dbfs = channel_powers['station_90000000_Hz_gain_40_dB']
    off_dbfs = channel_powers['empty_90200000_Hz_gain_40_dB']
    mean = statistics.mean(offsets)
    spread = statistics.stdev(offsets)
    ppm = mean * 1e6 / STATION_HZ
    on_linear = 10 ** (on_dbfs / 10)
    off_linear = 10 ** (off_dbfs / 10)
    signal_linear = on_linear - off_linear
    if signal_linear <= 0:
        raise ValueError('The station channel must have more power than the empty channel.')
    cnr = 10 * math.log10(signal_linear / off_linear)

    print(f'Mean carrier offset: {mean:+.6f} Hz')
    print(f'Sample standard deviation: {spread:.6f} Hz')
    print(f'Normalized offset: {ppm:+.6f} ppm')
    print(f'Nominal residual after +160 Hz: {mean - FINE_TUNING_HZ:+.6f} Hz')
    print(f'Difference from lab 01 mean: {ppm - LAB01_MEAN_PPM:+.6f} ppm')
    print(f'Station: {on_dbfs:+.6f} dBFS = {on_linear:.8g}')
    print(f'Empty channel: {off_dbfs:+.6f} dBFS = {off_linear:.8g}')
    print(f'Signal power: {signal_linear:.8g}')
    print(f'CNR: {cnr:.6f} dB')
    save_offset_plot(offsets, mean, args.output_dir / 'carrier_offset.pdf')
    if args.iq is not None:
        save_mpx_plot(args.iq, args.output_dir / 'mpx_from_iq.pdf')


if __name__ == '__main__':
    main()
