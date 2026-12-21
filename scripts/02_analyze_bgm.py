#!/usr/bin/env python3
"""
Stage 2: Analyze a pre-selected BGM file using librosa to extract BPM,
beat timestamps, downbeat estimates, and energy-based musical sections
for beat-synced rough cutting.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import librosa
import numpy as np


def estimate_downbeats(beat_frames: np.ndarray, onset_env: np.ndarray, beats_per_bar: int = 4) -> np.ndarray:
    if len(beat_frames) == 0:
        return np.array([], dtype=int)
    if len(beat_frames) < beats_per_bar:
        return beat_frames[:1]

    # Pick phase offset (0..beats_per_bar-1) with highest average onset strength
    best_phase = 0
    best_score = -1.0
    valid_max = len(onset_env) - 1
    clipped = np.clip(beat_frames, 0, valid_max)
    for phase in range(beats_per_bar):
        score = float(np.mean(onset_env[clipped[phase::beats_per_bar]]))
        if score > best_score:
            best_score = score
            best_phase = phase
    return beat_frames[best_phase::beats_per_bar]


def segment_sections(
    downbeats_ms: List[int],
    duration_ms: int,
    rms_times_ms: np.ndarray,
    rms_norm: np.ndarray,
    bars_per_phrase: int = 4,
) -> List[Dict[str, Any]]:
    if not downbeats_ms:
        return [{
            "section_id": "sec_01",
            "label": "main",
            "energy_tier": "medium",
            "start_ms": 0,
            "end_ms": duration_ms,
            "recommended_cut_beats": 4,
        }]

    boundaries = [0]
    for i in range(bars_per_phrase, len(downbeats_ms), bars_per_phrase):
        boundaries.append(downbeats_ms[i])
    if duration_ms - boundaries[-1] > 2000:
        boundaries.append(duration_ms)
    else:
        boundaries[-1] = duration_ms

    raw_sections: List[Dict[str, Any]] = []
    for i in range(len(boundaries) - 1):
        s_ms, e_ms = boundaries[i], boundaries[i + 1]
        mask = (rms_times_ms >= s_ms) & (rms_times_ms < e_ms)
        mean_e = float(np.mean(rms_norm[mask])) if np.any(mask) else 0.5
        if mean_e < 0.35:
            tier = "low"
            cut_beats = 4
        elif mean_e < 0.68:
            tier = "medium"
            cut_beats = 2
        else:
            tier = "high"
            cut_beats = 1
        raw_sections.append({
            "start_ms": s_ms,
            "end_ms": e_ms,
            "mean_energy": round(mean_e, 3),
            "energy_tier": tier,
            "recommended_cut_beats": cut_beats,
        })

    # Merge adjacent sections with identical energy tier to keep structure readable
    merged: List[Dict[str, Any]] = []
    for sec in raw_sections:
        if merged and merged[-1]["energy_tier"] == sec["energy_tier"]:
            merged[-1]["end_ms"] = sec["end_ms"]
            merged[-1]["mean_energy"] = round(
                (merged[-1]["mean_energy"] + sec["mean_energy"]) / 2.0, 3
            )
        else:
            merged.append(dict(sec))

    # Assign semantic labels
    for idx, sec in enumerate(merged, start=1):
        sec["section_id"] = f"sec_{idx:02d}"
        if idx == 1 and sec["energy_tier"] == "low":
            sec["label"] = "intro"
        elif idx == len(merged) and sec["energy_tier"] == "low":
            sec["label"] = "outro"
        elif sec["energy_tier"] == "high":
            sec["label"] = "climax"
        elif sec["energy_tier"] == "medium":
            sec["label"] = "build"
        else:
            sec["label"] = "bridge"

    return merged


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze BGM beats and energy structure.")
    parser.add_argument("--bgm", required=True, help="Path to the pre-selected BGM audio file.")
    parser.add_argument("--out", required=True, help="Output JSON path (e.g. beats.json).")
    parser.add_argument("--beats-per-bar", type=int, default=4, help="Beats per bar for downbeat grouping (default: 4).")
    args = parser.parse_args()

    bgm_path = Path(args.bgm).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not bgm_path.is_file():
        print(f"ERROR: BGM file not found: {bgm_path}", file=sys.stderr)
        return 1

    y, sr = librosa.load(str(bgm_path), sr=22050, mono=True)
    duration_ms = int(round((len(y) / float(sr)) * 1000))

    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr)
    tempo_bpm = float(np.asarray(tempo).reshape(-1)[0]) if np.asarray(tempo).size > 0 else 120.0

    beat_times_s = librosa.frames_to_time(beat_frames, sr=sr)
    beats_ms = [int(round(t * 1000)) for t in beat_times_s]

    downbeat_frames = estimate_downbeats(beat_frames, onset_env, args.beats_per_bar)
    downbeat_times_s = librosa.frames_to_time(downbeat_frames, sr=sr)
    downbeats_ms = [int(round(t * 1000)) for t in downbeat_times_s]

    rms = librosa.feature.rms(y=y)[0]
    rms_min, rms_max = float(np.min(rms)), float(np.max(rms))
    rms_norm = (rms - rms_min) / max(1e-6, rms_max - rms_min)
    rms_times_ms = librosa.frames_to_time(np.arange(len(rms)), sr=sr) * 1000.0

    sections = segment_sections(downbeats_ms, duration_ms, rms_times_ms, rms_norm)
    beat_interval_ms = int(round(60000.0 / max(1.0, tempo_bpm)))

    result = {
        "bgm_path": str(bgm_path),
        "duration_ms": duration_ms,
        "tempo_bpm": round(tempo_bpm, 2),
        "beat_interval_ms": beat_interval_ms,
        "beats_count": len(beats_ms),
        "beats_ms": beats_ms,
        "downbeats_ms": downbeats_ms,
        "sections": sections,
    }

    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Analyzed BGM ({duration_ms/1000:.1f}s): {tempo_bpm:.1f} BPM, "
        f"{len(beats_ms)} beats, {len(sections)} sections -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
