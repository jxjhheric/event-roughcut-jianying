#!/usr/bin/env python3
"""
Stage 4 Gate: Validate roughcut_edl.json before building a JianyingPro draft.
Checks required schema fields, file existence, source duration bounds,
timeline overlap/continuity, and beat-sync alignment accuracy.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def probe_duration_ms(path: Path) -> Optional[int]:
    if shutil.which("ffprobe"):
        cmd = [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            str(path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
            data = json.loads(proc.stdout)
            dur_s = float((data.get("format") or {}).get("duration") or 0.0)
            return int(round(dur_s * 1000))
        except Exception:
            pass
    try:
        from pymediainfo import MediaInfo
        mi = MediaInfo.parse(str(path))
        for tr in mi.tracks:
            if tr.track_type == "General" and tr.duration is not None:
                return int(round(float(tr.duration)))
    except Exception:
        return None
    return None


def resolve_local_path(raw_path: str) -> Path:
    # Support checking Windows paths when running under WSL
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", raw_path)
    if m and not Path(raw_path).exists():
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        wsl_candidate = Path(f"/mnt/{drive}/{rest}")
        if wsl_candidate.exists():
            return wsl_candidate
    return Path(raw_path)


def nearest_beat_delta(ts_ms: int, beats_ms: List[int]) -> Optional[int]:
    if not beats_ms:
        return None
    return min(abs(ts_ms - b) for b in beats_ms)


def validate_track(
    track_name: str,
    segments: List[Dict[str, Any]],
    duration_map: Dict[str, int],
    beats_ms: List[int],
    beat_tol_ms: int,
    errors: List[str],
    warnings: List[str],
) -> Dict[str, int]:
    prev_end: Optional[int] = None
    snapped = 0

    for idx, seg in enumerate(segments):
        sid = seg.get("segment_id") or f"{track_name}[{idx}]"
        raw_path = seg.get("path")
        if not raw_path:
            errors.append(f"{sid}: missing 'path'")
            continue

        resolved = resolve_local_path(raw_path)
        if not resolved.is_file():
            errors.append(f"{sid}: media file does not exist: {raw_path}")

        src_start = int(seg.get("source_start_ms", -1))
        src_dur = int(seg.get("source_duration_ms", 0))
        tgt_start = int(seg.get("target_start_ms", -1))
        tgt_dur = int(seg.get("target_duration_ms", 0))

        if src_start < 0 or src_dur <= 0:
            errors.append(f"{sid}: invalid source range ({src_start}ms, +{src_dur}ms)")
        if tgt_start < 0 or tgt_dur <= 0:
            errors.append(f"{sid}: invalid target range ({tgt_start}ms, +{tgt_dur}ms)")

        clip_dur = duration_map.get(seg.get("clip_id", "")) or duration_map.get(str(resolved))
        if clip_dur is None and resolved.is_file():
            clip_dur = probe_duration_ms(resolved)
            if clip_dur is not None:
                duration_map[str(resolved)] = clip_dur

        if clip_dur is not None and src_start + src_dur > clip_dur + 50:
            errors.append(
                f"{sid}: source end ({src_start + src_dur}ms) exceeds clip duration ({clip_dur}ms)"
            )

        if track_name == "main_track":
            if prev_end is not None:
                if tgt_start < prev_end:
                    errors.append(f"{sid}: overlaps previous segment ({tgt_start}ms < {prev_end}ms)")
                elif tgt_start > prev_end + 50:
                    warnings.append(f"{sid}: gap of {tgt_start - prev_end}ms after previous segment")
            prev_end = tgt_start + tgt_dur

            if beats_ms:
                delta = nearest_beat_delta(tgt_start, beats_ms)
                if delta is not None and delta <= beat_tol_ms:
                    snapped += 1
                elif delta is not None:
                    warnings.append(f"{sid}: cut at {tgt_start}ms is {delta}ms away from nearest beat")

    return {"count": len(segments), "beat_snapped": snapped, "end_ms": prev_end or 0}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate roughcut_edl.json before Jianying draft generation.")
    parser.add_argument("--edl", required=True, help="Path to roughcut_edl.json.")
    parser.add_argument("--footage-index", help="Optional path to footage_index.json for fast duration lookup.")
    parser.add_argument("--beats", help="Optional path to beats.json for beat-alignment verification.")
    parser.add_argument("--beat-tolerance-ms", type=int, default=80, help="Allowed ms delta from nearest beat (default: 80).")
    args = parser.parse_args()

    edl_path = Path(args.edl).expanduser().resolve()
    if not edl_path.is_file():
        print(f"ERROR: EDL file not found: {edl_path}", file=sys.stderr)
        return 1

    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    errors: List[str] = []
    warnings: List[str] = []

    for field in ("project_name", "canvas", "bgm", "main_track"):
        if field not in edl:
            errors.append(f"Missing required top-level field: '{field}'")

    canvas = edl.get("canvas") or {}
    if int(canvas.get("width", 0)) <= 0 or int(canvas.get("height", 0)) <= 0:
        errors.append("Invalid canvas width/height")

    bgm = edl.get("bgm") or {}
    if not bgm.get("path"):
        errors.append("Missing bgm.path")
    elif not resolve_local_path(bgm["path"]).is_file():
        errors.append(f"BGM file does not exist: {bgm['path']}")

    duration_map: Dict[str, int] = {}
    if args.footage_index:
        fi_path = Path(args.footage_index).expanduser().resolve()
        if fi_path.is_file():
            fi = json.loads(fi_path.read_text(encoding="utf-8"))
            for c in fi.get("clips") or []:
                if c.get("clip_id") and c.get("duration_ms"):
                    duration_map[c["clip_id"]] = int(c["duration_ms"])
                if c.get("path") and c.get("duration_ms"):
                    duration_map[str(resolve_local_path(c["path"]))] = int(c["duration_ms"])

    beats_ms: List[int] = []
    if args.beats:
        bp = Path(args.beats).expanduser().resolve()
        if bp.is_file():
            beats_ms = json.loads(bp.read_text(encoding="utf-8")).get("beats_ms") or []

    main_segments = edl.get("main_track") or []
    if not main_segments:
        errors.append("main_track is empty")

    main_summary = validate_track(
        "main_track", main_segments, duration_map, beats_ms, args.beat_tolerance_ms, errors, warnings
    )
    backup_segments = edl.get("backup_track") or []
    if backup_segments:
        validate_track(
            "backup_track", backup_segments, duration_map, [], args.beat_tolerance_ms, errors, warnings
        )

    print(f"EDL Validation Summary: {main_summary['count']} main clips, total {main_summary['end_ms']/1000:.2f}s")
    if beats_ms:
        print(f"Beat alignment (<= {args.beat_tolerance_ms}ms): {main_summary['beat_snapped']}/{main_summary['count']} cuts")

    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    if errors:
        print(f"FAILED with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print("PASSED: EDL is ready for JianyingPro draft export.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
