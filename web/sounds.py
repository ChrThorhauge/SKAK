"""
Move sounds for the browser, the same way vibecode_ui.py does it in pygame:

  * if the project's sounds/ folder has a file for a sound (Move.ogg, Capture.ogg,
    ...), that file is used;
  * otherwise the sound is generated in code. The formulas below are copied
    from vibecode_ui.py (_click, _bell, _mix, ...), so they sound the same;
  * when sound files are used and there is no Check file, check has no extra
    sound (Lichess style), exactly like the pygame version.

The browser gets a manifest {name: {"url", "builtin"}} and plays them with
the same rules as vibecode_ui.on_position_changed().
"""

import io
import os
import wave

import numpy as np

RATE = 44100

# Same names / fallbacks as SOUND_FILES in vibecode_ui.py
SOUND_FILES = {
    "move":     ["Move"],
    "capture":  ["Capture"],
    "castle":   ["Castle", "Move"],
    "check":    ["Check"],
    "game_end": ["Checkmate", "GenericNotify", "Victory"],
    "draw":     ["Draw", "GenericNotify"],
}
EXT_MIME = {".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav"}


def find_file(sound_dir, name):
    """(path, mimetype) of the user's sound file for `name`, or None."""
    if not sound_dir:
        return None
    for base in SOUND_FILES[name]:
        for ext in (".ogg", ".mp3", ".wav"):
            path = os.path.join(sound_dir, base + ext)
            # files under ~100 bytes are git-symlink stubs, not audio
            if os.path.exists(path) and os.path.getsize(path) > 100:
                return path, EXT_MIME[ext]
    return None


def manifest(sound_dir, url_for_name):
    """{name: {"url": ..., "builtin": bool}} for every sound that should play."""
    using_files = find_file(sound_dir, "move") is not None
    out = {}
    for name in SOUND_FILES:
        found = find_file(sound_dir, name)
        if found is None and name == "check" and using_files:
            continue                      # Lichess style: no extra sound on check
        out[name] = {"url": url_for_name(name), "builtin": found is None}
    return out


# ------------------------------------------------------------------ generated sounds
# Copied from vibecode_ui.py

def _band_noise(rate, n, low, high, seed):
    spectrum = np.fft.rfft(np.random.default_rng(seed).uniform(-1, 1, n))
    freqs = np.fft.rfftfreq(n, 1 / rate)
    spectrum[(freqs < low) | (freqs > high)] = 0
    return np.fft.irfft(spectrum, n)


def _click(rate, pitch=1.0, length=0.07, seed=1, snap=1.0):
    n = int(rate * length)
    t = np.arange(n) / rate
    tick = _band_noise(rate, n, 1200 * pitch, 6000 * pitch, seed)
    tick = tick / (np.max(np.abs(tick)) or 1) * np.exp(-t / 0.0022) * snap
    wood = (1.00 * np.sin(2 * np.pi * 1050 * pitch * t) * np.exp(-t / 0.009)
            + 0.70 * np.sin(2 * np.pi * 1720 * pitch * t + 1.1) * np.exp(-t / 0.006)
            + 0.45 * np.sin(2 * np.pi * 2650 * pitch * t + 2.3) * np.exp(-t / 0.004)
            + 0.55 * np.sin(2 * np.pi * 420 * pitch * t) * np.exp(-t / 0.012))
    return (tick + 0.55 * wood) * np.minimum(1.0, t / 0.0003)


def _bell(rate, freq, length, decay):
    t = np.arange(int(rate * length)) / rate
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * freq * 2.01 * t)
    return tone * np.exp(-t / decay) * np.minimum(1.0, t / 0.004)


def _mix(rate, length, *parts):
    out = np.zeros(int(rate * length))
    for start, samples, vol in parts:
        i = int(rate * start)
        n = min(samples.size, out.size - i)
        out[i:i + n] += samples[:n] * vol
    return out


def _snd_move(rate):
    return _click(rate)


def _snd_capture(rate):
    return _mix(rate, 0.10,
                (0.0, _click(rate, pitch=0.85, seed=2, snap=1.4), 1.0),
                (0.011, _click(rate, pitch=1.2, seed=3, snap=1.2), 0.8))


def _snd_castle(rate):
    return _mix(rate, 0.16,
                (0.0, _click(rate, seed=5), 1.0),
                (0.075, _click(rate, pitch=1.08, seed=6), 0.8))


def _snd_check(rate):
    return _mix(rate, 0.40,
                (0.0, _click(rate, seed=7), 1.0),
                (0.025, _bell(rate, 1318.5, 0.35, 0.08), 0.22))


def _snd_game_end(rate):
    return _mix(rate, 1.1,
                (0.0, _click(rate, seed=8), 1.0),
                (0.06, _bell(rate, 523.25, 1.0, 0.35), 0.3),
                (0.16, _bell(rate, 659.25, 0.9, 0.35), 0.3),
                (0.26, _bell(rate, 783.99, 0.8, 0.40), 0.3))


RECIPES = {"move": _snd_move, "capture": _snd_capture, "castle": _snd_castle,
           "check": _snd_check, "game_end": _snd_game_end, "draw": _snd_game_end}

_wav_cache = {}


def generated_wav(name):
    """The built-in sound as WAV bytes (16-bit mono, 44.1 kHz)."""
    if name not in _wav_cache:
        samples = RECIPES[name](RATE)
        peak = np.max(np.abs(samples)) or 1.0
        data = (samples / peak * 0.85 * 32767).astype("<i2")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(data.tobytes())
        _wav_cache[name] = buf.getvalue()
    return _wav_cache[name]
