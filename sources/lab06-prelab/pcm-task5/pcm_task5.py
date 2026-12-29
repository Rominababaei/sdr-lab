"""SDR Lab 06 - Offline PCM simulation (Task 5).
Run beside voice.wav:
    python -m pip install numpy scipy matplotlib
    python pcm_task5.py
Reproduces the notebook's numerical method, audio files and plot.
"""
import csv
from math import gcd
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from scipy.io import wavfile
from scipy.signal import resample_poly

# 1. Prepare the recording, as in the original notebook.
fs, x = wavfile.read("voice.wav")
if np.issubdtype(x.dtype, np.unsignedinteger):
    midpoint = 2 ** (np.iinfo(x.dtype).bits - 1)
    x = x.astype(np.float64) - midpoint
else:
    x = x.astype(np.float64)
if x.ndim == 2:
    x = np.mean(x, axis=1)
target_fs = 48000
if fs != target_fs:
    g = gcd(target_fs, fs)
    x = resample_poly(x, target_fs // g, fs // g)
    fs = target_fs
if x.size == 0 or not np.all(np.isfinite(x)):
    raise ValueError("Invalid audio file.")
peak = np.max(np.abs(x))
if peak == 0:
    raise ValueError("The audio file is silent.")
x = x / peak

print("Sampling rate:", fs, "Hz")
print("Number of samples:", len(x))
print("Duration:", len(x) / fs, "seconds")
print("RMS amplitude:", np.sqrt(np.mean(x ** 2)))
out = Path("results")
out.mkdir(exist_ok=True)


# 2. Uniform PCM quantization and offset-binary coding.
def quantize(x, n):
    scale = 2 ** (n - 1)
    codes = np.clip(np.round(x * scale), -scale,
                    scale - 1).astype(np.int64)
    return codes, codes / scale


def encode(codes, n):
    u = codes + 2 ** (n - 1)
    bits = ((u[:, None] >> np.arange(n - 1, -1, -1))
            & 1).astype(np.uint8)
    return bits.ravel()


# TODO 1: the inverse decoder.
def decode(bits, n):
    words = bits.reshape(-1, n)
    weights = 2 ** np.arange(n - 1, -1, -1, dtype=np.int64)
    u = words.astype(np.int64) @ weights
    return u - 2 ** (n - 1)


def calculate_sqnr(original, reconstructed):
    signal_power = np.mean(original ** 2)
    noise_power = np.mean((original - reconstructed) ** 2)
    if noise_power == 0:
        return np.inf
    return 10 * np.log10(signal_power / noise_power)


def save_audio(filename, signal):
    # Equal playback gain; no separate peak normalization.
    signal = np.clip(signal, -1, 1)
    audio = np.round(0.8 * signal * 32767).astype(np.int16)
    wavfile.write(str(out / filename), fs, audio)


save_audio("voice_original.wav", x)

# Exhaustive test of every valid integer code for each bit depth.
print("\nEncoder/Decoder verification")
for n in range(2, 17):
    all_codes = np.arange(-2 ** (n - 1), 2 ** (n - 1),
                          dtype=np.int64)
    test_codes = decode(encode(all_codes, n), n)
    errors = np.count_nonzero(all_codes != test_codes)
    print(f"n = {n:2d}, Test codes = {len(all_codes):5d}, Errors = {errors}")
    assert np.array_equal(all_codes, test_codes)

# TODO 2 and 3: SQNR for all n, and required audio samples.
bit_depths = np.arange(2, 17)
sqnr_measured, sqnr_theoretical, sqnr_speech = [], [], []
sqnr_rows = []
signal_power = np.mean(x ** 2)
speech_offset = 10 * np.log10(signal_power / 0.5)
print("\nSQNR results")
for n in bit_depths:
    n = int(n)
    codes, xq = quantize(x, n)
    decoded_codes = decode(encode(codes, n), n)
    decoding_errors = np.count_nonzero(codes != decoded_codes)
    assert decoding_errors == 0
    reconstructed = decoded_codes / 2 ** (n - 1)
    measured = calculate_sqnr(x, reconstructed)
    theory = 6.02 * n + 1.76
    speech_theory = theory + speech_offset
    difference = measured - theory
    sqnr_measured.append(measured)
    sqnr_theoretical.append(theory)
    sqnr_speech.append(speech_theory)
    sqnr_rows.append([n, 2 ** n, measured, theory, speech_theory,
                      difference, decoding_errors])
    print(f"{n:2d}: {measured:8.3f} dB; theory {theory:6.2f} dB; "
          f"decode errors = {decoding_errors}")
    if n in [12, 8, 6, 4, 2]:
        save_audio(f"voice_{n}.wav", reconstructed)

with open(out / "sqnr_results.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Bits", "Quantization levels", "Measured SQNR (dB)",
                     "Theoretical SQNR (dB)", "Speech approximation (dB)",
                     "Difference (dB)", "Decoding errors"])
    writer.writerows(sqnr_rows)

plt.figure(figsize=(10, 6))
plt.plot(bit_depths, sqnr_measured, "o-", linewidth=2,
         label="Measured SQNR (speech)")
plt.plot(bit_depths, sqnr_theoretical, "--", linewidth=2,
         label="Theory: 6.02n + 1.76")
plt.plot(bit_depths, sqnr_speech, ":", linewidth=2,
         label="Speech-power approximation")
plt.xlabel("Number of bits (n)")
plt.ylabel("SQNR (dB)")
plt.title("PCM Quantization: SQNR vs. Bit Depth")
plt.xticks(bit_depths)
plt.grid(True, alpha=0.3)
plt.legend()
plt.tight_layout()
plt.savefig(out / "sqnr_vs_bits.png", dpi=300)

# TODO 4: flip a fixed fraction of distinct bits.
n = 8
codes, xq = quantize(x, n)
bits = encode(codes, n)
rng = np.random.default_rng(42)
ber_rows = []
print("\nBit error simulation")
for p in [1e-4, 1e-3, 1e-2]:
    corrupted_bits = bits.copy()
    num_flips = int(round(p * bits.size))
    error_positions = rng.choice(bits.size, size=num_flips, replace=False)
    corrupted_bits[error_positions] ^= 1
    actual_errors = np.count_nonzero(corrupted_bits != bits)
    actual_ber = actual_errors / bits.size
    recovered_codes = decode(corrupted_bits, n)
    recovered_signal = recovered_codes / 2 ** (n - 1)
    snr = calculate_sqnr(x, recovered_signal)  # quantization + channel
    filename = f"voice_ber_{p:.0e}.wav"
    save_audio(filename, recovered_signal)
    ber_rows.append([p, bits.size, actual_errors, actual_ber, snr, filename])
    print(f"p = {p:.4g}; {actual_errors} / {bits.size}; "
          f"BER = {actual_ber:.10g}; SNR = {snr:.3f} dB")

with open(out / "ber_results.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Target BER", "Total bits", "Bit errors",
                     "Actual BER", "Output SNR (dB)", "Audio file"])
    writer.writerows(ber_rows)

print("\nAll results saved in:", out.resolve())
plt.show()
