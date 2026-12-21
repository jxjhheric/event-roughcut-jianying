#!/usr/bin/env python3
"""
Stage 5: Build a brand-new JianyingPro draft from a validated roughcut_edl.json
using pyJianYingDraft. Defaults to muted video tracks and canvas dimensions
matching the primary footage, with automatic WSL-to-Windows path normalization.
"""

import argparse
import inspect
import json
import os
import platform
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

try:
    import pyJianYingDraft as draft
except ImportError as exc:
    print(
        "ERROR: pyJianYingDraft is not installed. Run: pip install pyJianYingDraft",
        file=sys.stderr,
    )
    raise SystemExit(1) from exc


def ms_to_us(ms: int) -> int:
    return int(round(ms * 1000))


def is_wsl() -> bool:
    return "microsoft" in platform.release().lower() or "WSL_DISTRO_NAME" in os.environ


def normalize_media_path(raw_path: str, path_mode: str) -> str:
    """Convert WSL /mnt/<drive>/... paths to Windows <DRIVE>:\\... for JianyingPro."""
    if path_mode == "native":
        return raw_path

    if path_mode == "windows" or (path_mode == "auto" and is_wsl()):
        m = re.match(r"^/mnt/([a-zA-Z])/(.*)$", raw_path)
        if m:
            drive = m.group(1).upper()
            rest = m.group(2).replace("/", "\\")
            return f"{drive}:\\{rest}"
    return raw_path


def add_tracks_compat(script: Any, track_specs: List[tuple]) -> None:
    """Support both newer append_tracks(TrackSpec) and legacy add_track()."""
    if hasattr(script, "append_tracks") and hasattr(draft, "TrackSpec"):
        specs = [draft.TrackSpec(ttype, tname) for ttype, tname in track_specs]
        script.append_tracks(specs)
    else:
        for ttype, tname in track_specs:
            script.add_track(ttype, tname)


def create_draft_compat(
    draft_folder: Any, name: str, width: int, height: int, fps: int, allow_replace: bool
) -> Any:
    sig = inspect.signature(draft_folder.create_draft)
    kwargs: Dict[str, Any] = {"allow_replace": allow_replace}
    if "fps" in sig.parameters:
        kwargs["fps"] = fps
    return draft_folder.create_draft(name, width, height, **kwargs)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a JianyingPro draft from roughcut_edl.json.")
    parser.add_argument("--edl", required=True, help="Path to validated roughcut_edl.json.")
    parser.add_argument("--drafts-dir", required=True, help="Path to local JianyingPro Drafts folder.")
    parser.add_argument("--draft-name", help="Optional override for draft folder name.")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing draft with the same name.")
    parser.add_argument("--skip-backup-track", action="store_true", help="Do not create backup_video track.")
    parser.add_argument("--skip-chapter-markers", action="store_true", help="Do not create chapter marker text track.")
    parser.add_argument(
        "--path-mode",
        choices=["auto", "windows", "native"],
        default="auto",
        help="Path normalization mode for media references (default: auto).",
    )
    args = parser.parse_args()

    edl_path = Path(args.edl).expanduser().resolve()
    if not edl_path.is_file():
        print(f"ERROR: EDL file not found: {edl_path}", file=sys.stderr)
        return 1

    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    draft_name = args.draft_name or edl.get("project_name") or "event_roughcut"
    canvas = edl.get("canvas") or {}
    width = int(canvas.get("width", 1920))
    height = int(canvas.get("height", 1080))
    fps = int(canvas.get("fps", 30))

    drafts_dir = Path(args.drafts_dir).expanduser().resolve()
    drafts_dir.mkdir(parents=True, exist_ok=True)

    draft_folder = draft.DraftFolder(str(drafts_dir))
    script = create_draft_compat(
        draft_folder, draft_name, width, height, fps, allow_replace=args.overwrite
    )

    main_clips = edl.get("main_track") or []
    backup_clips = [] if args.skip_backup_track else (edl.get("backup_track") or [])
    chapters = [] if args.skip_chapter_markers else (edl.get("chapters") or [])

    track_specs = [
        (draft.TrackType.audio, "bgm"),
        (draft.TrackType.video, "main_video"),
    ]
    if backup_clips:
        track_specs.append((draft.TrackType.video, "backup_video"))
    if chapters:
        track_specs.append((draft.TrackType.text, "chapter_markers"))

    add_tracks_compat(script, track_specs)

    # 1. Main video track (muted by default: volume=0.0)
    timeline_end_ms = 0
    for seg in main_clips:
        media_path = normalize_media_path(seg["path"], args.path_mode)
        src_tr = draft.Timerange(ms_to_us(seg["source_start_ms"]), ms_to_us(seg["source_duration_ms"]))
        tgt_tr = draft.Timerange(ms_to_us(seg["target_start_ms"]), ms_to_us(seg["target_duration_ms"]))
        vol = float(seg.get("volume", 0.0))

        vseg = draft.VideoSegment(
            media_path,
            target_timerange=tgt_tr,
            source_timerange=src_tr,
            volume=vol,
        )
        script.add_segment(vseg, "main_video")
        timeline_end_ms = max(timeline_end_ms, int(seg["target_start_ms"]) + int(seg["target_duration_ms"]))

    # 2. Optional backup/alternate video track
    for seg in backup_clips:
        media_path = normalize_media_path(seg["path"], args.path_mode)
        src_tr = draft.Timerange(ms_to_us(seg["source_start_ms"]), ms_to_us(seg["source_duration_ms"]))
        tgt_tr = draft.Timerange(ms_to_us(seg["target_start_ms"]), ms_to_us(seg["target_duration_ms"]))
        vol = float(seg.get("volume", 0.0))

        bseg = draft.VideoSegment(
            media_path,
            target_timerange=tgt_tr,
            source_timerange=src_tr,
            volume=vol,
        )
        script.add_segment(bseg, "backup_video")

    # 3. BGM audio track
    bgm = edl.get("bgm") or {}
    if bgm.get("path"):
        bgm_path = normalize_media_path(bgm["path"], args.path_mode)
        bgm_src_start = int(bgm.get("source_start_ms", 0))
        bgm_dur = int(bgm.get("duration_ms") or timeline_end_ms)
        bgm_vol = float(bgm.get("volume", 1.0))

        aseg = draft.AudioSegment(
            bgm_path,
            target_timerange=draft.Timerange(0, ms_to_us(bgm_dur)),
            source_timerange=draft.Timerange(ms_to_us(bgm_src_start), ms_to_us(bgm_dur)),
            volume=bgm_vol,
        )
        fade_in_ms = int(bgm.get("fade_in_ms", 500))
        fade_out_ms = int(bgm.get("fade_out_ms", 2000))
        if fade_in_ms > 0 or fade_out_ms > 0:
            aseg.add_fade(f"{fade_in_ms / 1000.0:.2f}s", f"{fade_out_ms / 1000.0:.2f}s")
        script.add_segment(aseg, "bgm")

    # 4. Optional chapter marker text track (editorial guide)
    for ch in chapters:
        ch_start = int(ch["start_ms"])
        ch_dur = max(1000, min(2500, int(ch["end_ms"]) - ch_start))
        tseg = draft.TextSegment(
            f"【{ch['title']}】",
            draft.Timerange(ms_to_us(ch_start), ms_to_us(ch_dur)),
            style=draft.TextStyle(color=(1.0, 0.92, 0.2)),
            clip_settings=draft.ClipSettings(transform_y=0.82),
        )
        script.add_segment(tseg, "chapter_markers")

    script.save()
    out_draft_dir = drafts_dir / draft_name
    print(
        f"Draft created: {out_draft_dir}\n"
        f"Canvas: {width}x{height} @ {fps}fps | Main clips: {len(main_clips)} | "
        f"Backup clips: {len(backup_clips)} | Chapters: {len(chapters)} | "
        f"Total: {timeline_end_ms/1000:.2f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
