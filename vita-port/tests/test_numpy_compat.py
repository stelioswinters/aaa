"""Host-side contract tests for the small NumPy subset shipped on Vita.

These mirror the waveform, masking and PCM packing operations used by the
fourteen embedded games. They intentionally import the Vita shim, not NumPy.
"""
import math
import numpy as np


def main():
    sample_rate = 44100
    t = np.linspace(0.0, 0.025, int(sample_rate * 0.025), False)
    wave = np.sin(2 * np.pi * 440.0 * t) * np.exp(-5.0 * t / 0.025)
    wave += 0.2 * np.sin(2 * np.pi * 880.0 * t)
    pcm = (np.clip(wave, -1.0, 1.0) * 32767).astype(np.int16)
    stereo = np.ascontiguousarray(np.column_stack((pcm, pcm)))

    assert t.shape == (1102,)
    assert wave.shape == pcm.shape == (1102,)
    assert stereo.shape == (1102, 2)
    assert stereo.dtype == np.int16
    assert len(stereo.tobytes(order="C")) == 1102 * 2 * 2
    assert np.issubdtype(stereo.dtype, np.signedinteger)
    assert np.iinfo(stereo.dtype).min == -32768
    assert np.iinfo(stereo.dtype).max == 32767

    mask = (t > 0.005) & (t < 0.020)
    assert np.any(mask)
    selected = t[mask]
    assert len(selected) > 0
    assert all(0.005 < value < 0.020 for value in selected)

    saw = 2 * (t * 440.0 - np.floor(t * 440.0 + 0.5))
    assert saw.shape == t.shape
    assert np.max(np.abs(saw)) <= 1.0

    zero = np.zeros_like(t)
    one = np.ones_like(t)
    zero[:16] = np.linspace(0.0, 1.0, 16)
    assert zero[0] == 0.0
    assert zero[15] == 1.0
    assert one.size == t.size

    pieces = np.concatenate((pcm[:64], pcm[64:128]))
    assert pieces.shape == (128,)
    assert pieces.dtype == np.int16

    frequencies = np.array([220, 330, 440], dtype=np.int16)
    assert frequencies[1] == 330
    assert list(np.sign(np.array([-2.0, 0.0, 2.0]))) == [-1, 0, 1]

    noise = np.random.normal(0.0, 0.15, 128)
    assert noise.shape == (128,)
    assert math.isfinite(float(np.sqrt(np.mean(noise * noise))))

    # WireBlock creates interleaved stereo PCM using 2D slice assignment.
    pcm_buffer = np.zeros((128, 2), dtype=np.int16)
    mono = (np.sin(2 * np.pi * 220.0 * np.linspace(0.0, 0.01, 128, False)) * 12000).astype(np.int16)
    pcm_buffer[:, 0] = pcm_buffer[:, 1] = mono
    assert pcm_buffer.shape == (128, 2)
    assert list(pcm_buffer[:, 0]) == list(mono)
    assert list(pcm_buffer[:, 1]) == list(mono)
    # WireBlock passes this 2D int16 array as Sound(buffer=...).
    raw_pcm = pcm_buffer.tobytes(order="C")
    assert len(raw_pcm) == 128 * 2 * 2

    # MirrorBlock modifies selected samples in place through a boolean mask.
    mixed = np.zeros_like(t)
    segment_mask = (t > 0.004) & (t < 0.010)
    segment = np.sin(2 * np.pi * 330.0 * t[segment_mask])
    mixed[segment_mask] += segment * 0.25
    outside_mask = (t <= 0.004) | (t >= 0.010)
    assert np.any(mixed[segment_mask] != 0.0)
    assert all(value == 0.0 for value in mixed[outside_mask])

    print("Vita NumPy compatibility tests passed.")


if __name__ == "__main__":
    main()
