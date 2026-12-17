"""Small pygame.sndarray bridge for pygame_sdl2 on PS Vita.

The Vita package intentionally ships no compiled NumPy dependency. ArcadeBlock
only needs generated PCM arrays, so this module converts those arrays to WAV
bytes and lets SDL_mixer decode/play them.
"""
from __future__ import annotations

from io import BytesIO
import wave


def make_sound(samples):
    import numpy as np
    import pygame

    data = np.asarray(samples)
    if data.dtype != np.int16:
        data = data.astype(np.int16, copy=False)
    if data.ndim == 1:
        channels = 1
    elif data.ndim == 2 and data.shape[1] in (1, 2):
        channels = data.shape[1]
        if channels == 1:
            data = data[:, 0]
    else:
        raise ValueError("Audio samples must be mono or stereo PCM")

    mixer_spec = pygame.mixer.get_init() if pygame.mixer.get_init else None
    rate = int(mixer_spec[0]) if mixer_spec else 44100
    pcm = np.ascontiguousarray(data).tobytes(order="C")
    stream = BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    stream.seek(0)
    return pygame.mixer.Sound(stream)


# Reading samples back is intentionally unsupported. ArcadeBlock checks for
# these functions before attempting optional loudness normalization.
