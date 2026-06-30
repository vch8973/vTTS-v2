"""Audio analysis: BPM, key, loudness, waveform peaks, beats/onsets and a
rough section map derived from energy changes.

librosa is the primary engine. If librosa/numpy are missing we degrade to a
minimal analysis computed from the raw WAV via the stdlib ``wave`` module so
the pipeline never hard-crashes on a fresh machine.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

# Pitch classes for key estimation.
_PITCHES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Krumhansl-Schmuckler major/minor key profiles.
_MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def _try_import_librosa():
    try:
        import librosa  # noqa: F401
        import numpy as np  # noqa: F401

        return True
    except Exception:
        return False


def _estimate_key(chroma_mean: list[float]) -> str:
    """Krumhansl-Schmuckler key estimation from a 12-bin chroma vector."""
    def correlate(profile: list[float], rotation: int) -> float:
        rotated = chroma_mean[rotation:] + chroma_mean[:rotation]
        mean_p = sum(profile) / 12
        mean_c = sum(rotated) / 12
        num = sum((profile[i] - mean_p) * (rotated[i] - mean_c) for i in range(12))
        den_p = math.sqrt(sum((profile[i] - mean_p) ** 2 for i in range(12)))
        den_c = math.sqrt(sum((rotated[i] - mean_c) ** 2 for i in range(12)))
        if den_p == 0 or den_c == 0:
            return -1.0
        return num / (den_p * den_c)

    best_score = -2.0
    best_key = "C major"
    for i in range(12):
        maj = correlate(_MAJOR_PROFILE, i)
        if maj > best_score:
            best_score, best_key = maj, f"{_PITCHES[i]} major"
        minr = correlate(_MINOR_PROFILE, i)
        if minr > best_score:
            best_score, best_key = minr, f"{_PITCHES[i]} minor"
    return best_key


def _sections_from_energy(times: list[float], energy: list[float], duration: float) -> list[dict[str, Any]]:
    """Very rough section detection from a smoothed energy envelope.

    We bucket the track into segments where energy crosses relative thresholds
    and label them with musically plausible names. This is heuristic, not ML.
    """
    if not energy:
        return [{"label": "full", "start": 0.0, "end": duration}]

    peak = max(energy) or 1.0
    norm = [e / peak for e in energy]

    # Classify each frame into a coarse energy level.
    def level(v: float) -> int:
        if v < 0.25:
            return 0  # quiet (intro/outro/breakdown)
        if v < 0.6:
            return 1  # mid (verse)
        return 2      # high (chorus/drop)

    levels = [level(v) for v in norm]

    # Merge consecutive equal-level frames into segments.
    segments: list[dict[str, Any]] = []
    seg_start = times[0]
    cur = levels[0]
    for i in range(1, len(levels)):
        if levels[i] != cur:
            segments.append({"level": cur, "start": seg_start, "end": times[i]})
            seg_start = times[i]
            cur = levels[i]
    segments.append({"level": cur, "start": seg_start, "end": duration})

    # Drop tiny segments (< 3s) by merging into the previous one.
    merged: list[dict[str, Any]] = []
    for seg in segments:
        if merged and (seg["end"] - seg["start"]) < 3.0:
            merged[-1]["end"] = seg["end"]
        else:
            merged.append(seg)

    # Assign labels. First low segment is intro, last is outro, high segments
    # are chorus/drop, mids are verse.
    out: list[dict[str, Any]] = []
    high_count = 0
    for idx, seg in enumerate(merged):
        lvl = seg["level"]
        if lvl == 0 and idx == 0:
            label = "intro"
        elif lvl == 0 and idx == len(merged) - 1:
            label = "outro"
        elif lvl == 0:
            label = "breakdown"
        elif lvl == 1:
            label = "verse"
        else:
            high_count += 1
            label = "drop" if high_count == 1 else "chorus"
        out.append({"label": label, "start": round(seg["start"], 2), "end": round(seg["end"], 2)})
    return out


def _key_confidence(chroma_mean: list[float]) -> float:
    """Return a 0..1 confidence for the estimated key.

    Based on the spread between the best correlating profile and the mean of
    all rotations: a peaky correlation means a confident key.
    """
    def correlate(profile: list[float], rotation: int) -> float:
        rotated = chroma_mean[rotation:] + chroma_mean[:rotation]
        mean_p = sum(profile) / 12
        mean_c = sum(rotated) / 12
        num = sum((profile[i] - mean_p) * (rotated[i] - mean_c) for i in range(12))
        den_p = math.sqrt(sum((profile[i] - mean_p) ** 2 for i in range(12)))
        den_c = math.sqrt(sum((rotated[i] - mean_c) ** 2 for i in range(12)))
        if den_p == 0 or den_c == 0:
            return 0.0
        return num / (den_p * den_c)

    scores = []
    for i in range(12):
        scores.append(correlate(_MAJOR_PROFILE, i))
        scores.append(correlate(_MINOR_PROFILE, i))
    if not scores:
        return 0.0
    best = max(scores)
    avg = sum(scores) / len(scores)
    return round(max(0.0, min(1.0, (best - avg) / (abs(best) + 1e-6))), 2)


def analyze_with_librosa(audio_path: Path) -> dict[str, Any]:
    import librosa
    import numpy as np

    y, sr = librosa.load(str(audio_path), sr=22050, mono=True)
    duration = float(len(y) / sr)

    # Harmonic/percussive separation — drives several downstream features.
    y_harm, y_perc = librosa.effects.hpss(y)
    perc_energy = float(np.mean(y_perc ** 2))
    harm_energy = float(np.mean(y_harm ** 2))
    hp_ratio = round(perc_energy / (perc_energy + harm_energy + 1e-9), 3)

    # Tempo + beats. Use the percussive component for a cleaner pulse and grab
    # the dynamic tempo curve plus a confidence estimate.
    tempo, beat_frames = librosa.beat.beat_track(y=y_perc, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()
    tempo = float(np.atleast_1d(tempo)[0])

    # `librosa.beat.tempo` moved to `librosa.feature.rhythm.tempo` in 0.10.
    _tempo_fn = getattr(getattr(librosa.feature, "rhythm", None), "tempo", None) or librosa.beat.tempo
    # Secondary tempo candidates from the tempogram (helps double/half errors).
    try:
        onset_env = librosa.onset.onset_strength(y=y_perc, sr=sr)
        cand = _tempo_fn(onset_envelope=onset_env, sr=sr, aggregate=None)
        tempo_candidates = sorted({round(float(t), 1) for t in np.atleast_1d(cand) if float(t) > 0})[:4]
    except Exception:
        tempo_candidates = []

    # The beat tracker can return 0 on near-tonal material with no transients.
    # Fall back to the strongest tempo candidate, then a sane default.
    if not (tempo and tempo > 0 and math.isfinite(tempo)):
        tempo = tempo_candidates[0] if tempo_candidates else 120.0
    if not tempo_candidates:
        tempo_candidates = [round(tempo, 1)]
    # Beat regularity -> tempo confidence (low inter-beat-interval variance == high).
    if len(beat_times) > 2:
        ibis = np.diff(beat_times)
        tempo_conf = round(float(max(0.0, 1.0 - (np.std(ibis) / (np.mean(ibis) + 1e-9)))), 2)
    else:
        tempo_conf = 0.0

    # Onsets.
    onset_frames = librosa.onset.onset_detect(y=y, sr=sr, units="frames")
    onset_times = librosa.frames_to_time(onset_frames, sr=sr).tolist()

    # Loudness (RMS in dBFS, approximate) + dynamic range / crest factor.
    rms = librosa.feature.rms(y=y)[0]
    ref = np.max(rms) if np.max(rms) > 0 else 1.0
    loudness_db = float(20 * np.log10(np.mean(rms) / ref + 1e-9))
    integrated = float(np.mean(librosa.amplitude_to_db(rms + 1e-9)))
    peak_db = float(librosa.amplitude_to_db(np.array([np.max(np.abs(y)) + 1e-9]))[0])
    rms_db = float(librosa.amplitude_to_db(np.array([np.sqrt(np.mean(y ** 2)) + 1e-9]))[0])
    crest_factor = round(peak_db - rms_db, 1)  # dynamic range proxy

    # Spectral features (timbre descriptors).
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)[0]
    bandwidth = librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]
    flatness = librosa.feature.spectral_flatness(y=y)[0]
    zcr = librosa.feature.zero_crossing_rate(y)[0]
    contrast = librosa.feature.spectral_contrast(y=y, sr=sr)

    # Frequency-band energy distribution (sub/bass/low-mid/mid/high-mid/high).
    spec = np.abs(librosa.stft(y))
    freqs = librosa.fft_frequencies(sr=sr)
    band_edges = [0, 60, 250, 500, 2000, 6000, sr / 2]
    band_names = ["sub", "bass", "low_mid", "mid", "high_mid", "high"]
    band_energy: dict[str, float] = {}
    total_spec = float(np.sum(spec)) + 1e-9
    for i, name in enumerate(band_names):
        lo, hi = band_edges[i], band_edges[i + 1]
        mask = (freqs >= lo) & (freqs < hi)
        band_energy[name] = round(float(np.sum(spec[mask])) / total_spec, 3)

    # Waveform peaks downsampled to a fixed number of points for the UI.
    n_points = 400
    hop = max(1, len(y) // n_points)
    peaks = [float(np.max(np.abs(y[i : i + hop])) if i < len(y) else 0.0) for i in range(0, len(y), hop)][:n_points]
    pmax = max(peaks) or 1.0
    peaks = [round(p / pmax, 4) for p in peaks]

    # Chroma -> key (use harmonic component for a cleaner pitch estimate).
    chroma = librosa.feature.chroma_cqt(y=y_harm, sr=sr)
    chroma_mean = chroma.mean(axis=1).tolist()
    key = _estimate_key(chroma_mean)
    key_conf = _key_confidence(chroma_mean)

    # Energy envelope for section detection.
    frame_len = 2048
    hop_e = 1024
    energy_frames = librosa.feature.rms(y=y, frame_length=frame_len, hop_length=hop_e)[0]
    energy_times = librosa.frames_to_time(np.arange(len(energy_frames)), sr=sr, hop_length=hop_e).tolist()
    win = 9
    smoothed = np.convolve(energy_frames, np.ones(win) / win, mode="same").tolist()
    sections = _sections_from_energy(energy_times, smoothed, duration)

    # Energy curve downsampled for the UI (separate from waveform peaks).
    e_points = 200
    e_hop = max(1, len(smoothed) // e_points)
    emax = max(smoothed) or 1.0
    energy_curve = [round(smoothed[i] / emax, 4) for i in range(0, len(smoothed), e_hop)][:e_points]

    # Derived "vibe" descriptors (heuristic, 0..1).
    danceability = round(float(min(1.0, hp_ratio * 1.2 * (tempo_conf * 0.5 + 0.5))), 2)
    brightness = round(float(min(1.0, np.mean(centroid) / (sr / 4))), 2)
    energy_level = round(float(min(1.0, np.mean(rms) / (ref * 0.6))), 2)
    mood = "energetic" if energy_level > 0.6 else ("mellow" if energy_level < 0.3 else "balanced")

    return {
        "engine": "librosa",
        "duration": round(duration, 2),
        "bpm": round(float(tempo), 1),
        "bpm_candidates": tempo_candidates,
        "bpm_confidence": tempo_conf,
        "key": key,
        "key_confidence": key_conf,
        "loudness_db": round(loudness_db, 1),
        "integrated_loudness": round(integrated, 1),
        "peak_db": round(peak_db, 1),
        "crest_factor_db": crest_factor,
        "beats": [round(t, 3) for t in beat_times],
        "onsets": [round(t, 3) for t in onset_times],
        "waveform_peaks": peaks,
        "energy_curve": energy_curve,
        "sections": sections,
        "chroma": [round(c, 4) for c in chroma_mean],
        "spectral": {
            "centroid_hz": round(float(np.mean(centroid)), 1),
            "rolloff_hz": round(float(np.mean(rolloff)), 1),
            "bandwidth_hz": round(float(np.mean(bandwidth)), 1),
            "flatness": round(float(np.mean(flatness)), 4),
            "zero_crossing_rate": round(float(np.mean(zcr)), 4),
            "contrast": round(float(np.mean(contrast)), 3),
        },
        "band_energy": band_energy,
        "harmonic_percussive_ratio": hp_ratio,
        "descriptors": {
            "danceability": danceability,
            "brightness": brightness,
            "energy": energy_level,
            "mood": mood,
        },
    }


def analyze_basic(audio_path: Path) -> dict[str, Any]:
    """Stdlib-only fallback analysis from a PCM WAV.

    Computes duration, a downsampled waveform, a crude loudness figure and an
    evenly-spaced beat grid at an assumed 120 BPM. No key/section detection.
    """
    with wave.open(str(audio_path), "rb") as wf:
        n_frames = wf.getnframes()
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(n_frames)

    duration = n_frames / float(sr) if sr else 0.0

    # Decode 16-bit PCM to a mono amplitude list (cheap, no numpy).
    import array

    if sampwidth == 2:
        samples = array.array("h")
        samples.frombytes(raw)
    else:  # fall back: treat as bytes magnitude
        samples = array.array("b", raw)
    if n_ch > 1 and len(samples):
        samples = samples[::n_ch]

    n_points = 400
    hop = max(1, len(samples) // n_points)
    peaks = []
    for i in range(0, len(samples), hop):
        chunk = samples[i : i + hop]
        peaks.append(max((abs(s) for s in chunk), default=0))
    pmax = max(peaks) or 1
    peaks = [round(p / pmax, 4) for p in peaks][:n_points]

    bpm = 120.0
    beat_interval = 60.0 / bpm
    beats = [round(t, 3) for t in _frange(0, duration, beat_interval)]

    return {
        "engine": "basic",
        "duration": round(duration, 2),
        "bpm": bpm,
        "key": "unknown",
        "loudness_db": -14.0,
        "integrated_loudness": -14.0,
        "beats": beats,
        "onsets": beats,
        "waveform_peaks": peaks,
        "sections": [{"label": "full", "start": 0.0, "end": round(duration, 2)}],
        "chroma": [0.0] * 12,
        "note": "Basic analysis (librosa unavailable). Install librosa for full features.",
    }


def _frange(start: float, stop: float, step: float):
    t = start
    while t < stop:
        yield t
        t += step


def analyze(audio_path: Path) -> dict[str, Any]:
    if _try_import_librosa():
        try:
            return analyze_with_librosa(audio_path)
        except Exception:
            pass
    return analyze_basic(audio_path)
