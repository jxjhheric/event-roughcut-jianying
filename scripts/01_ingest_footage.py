#!/usr/bin/env python3
"""
Stage 1: Scan local event footage directory, extract media metadata (ffprobe
with automatic pymediainfo fallback), pre-filter unusable clips
(corrupt/short/blurry/extreme exposure), detect primary footage canvas profile,
and generate labeled contact sheets.
"""

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

VIDEO_EXTS = {".mp4", ".mov", ".mxf", ".mkv", ".avi", ".mts", ".m2ts", ".m4v"}
STANDARD_FPS = [24, 25, 30, 50, 60]


def snap_fps(raw_fps: float) -> int:
    if raw_fps <= 0:
        return 30
    return min(STANDARD_FPS, key=lambda x: abs(x - raw_fps))


def parse_fraction(val: Optional[str]) -> float:
    if not val or val in ("0/0", "N/A"):
        return 0.0
    if "/" in val:
        num, den = val.split("/", 1)
        try:
            den_f = float(den)
            return float(num) / den_f if den_f != 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return float(val)
    except ValueError:
        return 0.0


def probe_with_pymediainfo(path: Path) -> Optional[Dict[str, Any]]:
    try:
        from pymediainfo import MediaInfo
    except ImportError:
        return None
    try:
        mi = MediaInfo.parse(str(path))
    except Exception:
        return None

    streams: List[Dict[str, Any]] = []
    fmt_duration = 0.0
    creation_time: Optional[str] = None

    for tr in mi.tracks:
        if tr.track_type == "General":
            if tr.duration is not None:
                fmt_duration = float(tr.duration) / 1000.0
            creation_time = (
                getattr(tr, "encoded_date", None)
                or getattr(tr, "tagged_date", None)
                or getattr(tr, "file_last_modification_date", None)
            )
            if isinstance(creation_time, str):
                creation_time = creation_time.replace("UTC ", "").strip()
        elif tr.track_type == "Video":
            rot = 0
            if getattr(tr, "rotation", None) is not None:
                try:
                    rot = int(round(float(tr.rotation))) % 360
                except (ValueError, TypeError):
                    rot = 0
            fps_val = getattr(tr, "frame_rate", None) or getattr(tr, "original_frame_rate", None) or 0.0
            dur_s = float(tr.duration) / 1000.0 if tr.duration is not None else fmt_duration
            streams.append({
                "codec_type": "video",
                "width": int(tr.width or 0),
                "height": int(tr.height or 0),
                "avg_frame_rate": str(fps_val),
                "r_frame_rate": str(fps_val),
                "duration": str(dur_s),
                "tags": {"rotate": str(rot)} if rot else {},
            })
        elif tr.track_type == "Audio":
            streams.append({"codec_type": "audio"})

    if not streams:
        return None
    return {
        "streams": streams,
        "format": {
            "duration": str(fmt_duration),
            "tags": {"creation_time": creation_time} if creation_time else {},
        },
    }


def run_ffprobe(path: Path) -> Optional[Dict[str, Any]]:
    if shutil.which("ffprobe"):
        cmd = [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return json.loads(proc.stdout)
        except Exception:
            pass
    return probe_with_pymediainfo(path)


def get_rotation(vstream: Dict[str, Any]) -> int:
    tags = vstream.get("tags") or {}
    if "rotate" in tags:
        try:
            return int(tags["rotate"]) % 360
        except ValueError:
            pass
    for sd in vstream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(sd["rotation"]) % 360
            except ValueError:
                pass
    return 0


def format_ts(ms: int) -> str:
    total_s = ms / 1000.0
    mins = int(total_s // 60)
    secs = total_s % 60
    return f"{mins:02d}:{secs:04.1f}"


def sample_frames_and_contact_sheet(
    video_path: Path,
    duration_ms: int,
    frames_count: int,
    sheet_path: Path,
    thumb_width: int = 384,
) -> Tuple[float, float, Optional[str]]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return 0.0, 0.0, None

    ratios = np.linspace(0.15, 0.85, max(1, frames_count))
    sharpness_vals: List[float] = []
    luma_vals: List[float] = []
    thumbs: List[Image.Image] = []

    for r in ratios:
        ts_ms = int(duration_ms * float(r))
        cap.set(cv2.CAP_PROP_POS_MSEC, ts_ms)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        luma = float(np.mean(gray))
        sharpness_vals.append(sharpness)
        luma_vals.append(luma)

        h, w = frame.shape[:2]
        scale = thumb_width / max(1, w)
        thumb_h = max(1, int(round(h * scale)))
        resized = cv2.resize(frame, (thumb_width, thumb_h), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        draw = ImageDraw.Draw(img)
        label = f"{format_ts(ts_ms)} | S:{sharpness:.0f}"
        draw.rectangle([4, 4, 150, 24], fill=(0, 0, 0))
        draw.text((8, 8), label, fill=(255, 255, 0))
        thumbs.append(img)

    cap.release()

    if not thumbs:
        return 0.0, 0.0, None

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    max_h = max(t.height for t in thumbs)
    total_w = sum(t.width for t in thumbs)
    canvas = Image.new("RGB", (total_w, max_h), (16, 16, 16))
    x_offset = 0
    for t in thumbs:
        canvas.paste(t, (x_offset, 0))
        x_offset += t.width
    canvas.save(sheet_path, quality=85)

    return (
        float(np.median(sharpness_vals)),
        float(np.median(luma_vals)),
        str(sheet_path.name),
    )


def discover_videos(footage_dir: Path, recursive: bool) -> List[Path]:
    iterator = footage_dir.rglob("*") if recursive else footage_dir.iterdir()
    files = [
        p
        for p in iterator
        if p.is_file()
        and p.suffix.lower() in VIDEO_EXTS
        and "_roughcut_work" not in p.parts
    ]
    return sorted(files, key=lambda p: p.name.lower())


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest event footage and generate contact sheets.")
    parser.add_argument("--footage-dir", required=True, help="Local directory containing event video clips.")
    parser.add_argument("--out-dir", required=True, help="Working directory for footage_index.json and contact sheets.")
    parser.add_argument("--min-duration", type=float, default=1.5, help="Minimum clip duration in seconds (default: 1.5).")
    parser.add_argument("--blur-threshold", type=float, default=30.0, help="Median Laplacian sharpness threshold (default: 30.0).")
    parser.add_argument("--luma-min", type=float, default=15.0, help="Minimum median luma to avoid black frames (default: 15.0).")
    parser.add_argument("--luma-max", type=float, default=242.0, help="Maximum median luma to avoid blown-out frames (default: 242.0).")
    parser.add_argument("--frames-per-clip", type=int, default=4, help="Keyframes per contact sheet (default: 4).")
    parser.add_argument("--recursive", action="store_true", help="Scan subdirectories recursively.")
    args = parser.parse_args()

    footage_dir = Path(args.footage_dir).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    sheets_dir = out_dir / "contact_sheets"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not footage_dir.is_dir():
        print(f"ERROR: Footage directory not found: {footage_dir}", file=sys.stderr)
        return 1

    video_files = discover_videos(footage_dir, args.recursive)
    if not video_files:
        print(f"ERROR: No video files found in {footage_dir}", file=sys.stderr)
        return 1

    raw_clips: List[Dict[str, Any]] = []
    min_dur_ms = int(args.min_duration * 1000)

    for idx, vpath in enumerate(video_files, start=1):
        probe = run_ffprobe(vpath)
        if not probe:
            raw_clips.append({
                "filename": vpath.name,
                "path": str(vpath),
                "duration_ms": 0,
                "width": 0,
                "height": 0,
                "fps": 0.0,
                "has_audio": False,
                "creation_time": None,
                "mtime_iso": datetime.fromtimestamp(vpath.stat().st_mtime, tz=timezone.utc).isoformat(),
                "sharpness_median": 0.0,
                "luma_median": 0.0,
                "status": "reject_corrupt",
                "reject_reason": "media probe failed",
                "contact_sheet": None,
            })
            continue

        streams = probe.get("streams") or []
        fmt = probe.get("format") or {}
        vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
        astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

        if not vstream:
            raw_clips.append({
                "filename": vpath.name,
                "path": str(vpath),
                "duration_ms": 0,
                "width": 0,
                "height": 0,
                "fps": 0.0,
                "has_audio": astream is not None,
                "creation_time": None,
                "mtime_iso": datetime.fromtimestamp(vpath.stat().st_mtime, tz=timezone.utc).isoformat(),
                "sharpness_median": 0.0,
                "luma_median": 0.0,
                "status": "reject_corrupt",
                "reject_reason": "no video stream",
                "contact_sheet": None,
            })
            continue

        width = int(vstream.get("width") or 0)
        height = int(vstream.get("height") or 0)
        rot = get_rotation(vstream)
        if rot in (90, 270):
            width, height = height, width

        fps = parse_fraction(vstream.get("avg_frame_rate")) or parse_fraction(vstream.get("r_frame_rate"))
        dur_s = float(fmt.get("duration") or vstream.get("duration") or 0.0)
        duration_ms = int(round(dur_s * 1000))

        tags = fmt.get("tags") or {}
        vtags = vstream.get("tags") or {}
        creation_time = tags.get("creation_time") or vtags.get("creation_time")
        mtime_iso = datetime.fromtimestamp(vpath.stat().st_mtime, tz=timezone.utc).isoformat()

        status = "ok"
        reject_reason = None
        sharpness_med = 0.0
        luma_med = 0.0
        sheet_rel = None

        if duration_ms < min_dur_ms:
            status = "reject_short"
            reject_reason = f"duration {duration_ms}ms < {min_dur_ms}ms"
        else:
            temp_sheet_name = f"tmp_{idx:04d}.jpg"
            sharpness_med, luma_med, saved_name = sample_frames_and_contact_sheet(
                vpath, duration_ms, args.frames_per_clip, sheets_dir / temp_sheet_name
            )
            if saved_name:
                sheet_rel = f"contact_sheets/{saved_name}"
            if sharpness_med < args.blur_threshold:
                status = "reject_blur"
                reject_reason = f"sharpness {sharpness_med:.1f} < {args.blur_threshold}"
            elif luma_med < args.luma_min or luma_med > args.luma_max:
                status = "reject_exposure"
                reject_reason = f"luma {luma_med:.1f} outside [{args.luma_min}, {args.luma_max}]"

        raw_clips.append({
            "filename": vpath.name,
            "path": str(vpath),
            "duration_ms": duration_ms,
            "width": width,
            "height": height,
            "fps": round(fps, 3),
            "has_audio": astream is not None,
            "creation_time": creation_time,
            "mtime_iso": mtime_iso,
            "sharpness_median": round(sharpness_med, 2),
            "luma_median": round(luma_med, 2),
            "status": status,
            "reject_reason": reject_reason,
            "contact_sheet": sheet_rel,
        })

    # Sort chronologically by creation_time (fallback to mtime_iso + filename)
    raw_clips.sort(key=lambda c: (c["creation_time"] or c["mtime_iso"], c["filename"].lower()))

    # Assign final clip_ids and rename contact sheets cleanly
    clips: List[Dict[str, Any]] = []
    profile_counter: Counter = Counter()

    for idx, c in enumerate(raw_clips, start=1):
        clip_id = f"clip_{idx:03d}"
        if c["contact_sheet"]:
            old_p = out_dir / c["contact_sheet"]
            new_rel = f"contact_sheets/{clip_id}.jpg"
            new_p = out_dir / new_rel
            if old_p.exists():
                if new_p.exists():
                    new_p.unlink()
                old_p.rename(new_p)
                c["contact_sheet"] = new_rel

        c["clip_id"] = clip_id
        c.pop("mtime_iso", None)
        clips.append(c)

        if c["status"] == "ok" and c["width"] > 0 and c["height"] > 0:
            profile_counter[(c["width"], c["height"], snap_fps(c["fps"]))] += 1

    if profile_counter:
        pw, ph, pfps = profile_counter.most_common(1)[0][0]
    else:
        pw, ph, pfps = 1920, 1080, 30

    accepted_count = sum(1 for c in clips if c["status"] == "ok")
    index_data = {
        "footage_dir": str(footage_dir),
        "primary_profile": {"width": pw, "height": ph, "fps": pfps},
        "summary": {
            "total_files": len(clips),
            "accepted": accepted_count,
            "rejected": len(clips) - accepted_count,
        },
        "clips": clips,
    }

    index_path = out_dir / "footage_index.json"
    index_path.write_text(json.dumps(index_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Ingested {len(clips)} files ({accepted_count} ok, {len(clips) - accepted_count} rejected). "
        f"Primary profile: {pw}x{ph} @ {pfps}fps -> {index_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
