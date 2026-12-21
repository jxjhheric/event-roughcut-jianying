# EDL & Intermediate Data Schema

All timestamps and durations across the pipeline use integer **milliseconds (`ms`)** for readability and precision. `03_build_jianying_draft.py` converts milliseconds to microseconds (`ms * 1000`) when calling `pyJianYingDraft`.

## 1. `footage_index.json` (Output of `01_ingest_footage.py`)

```json
{
  "footage_dir": "F:\\Events\\2026-12-Activity",
  "primary_profile": {
    "width": 1920,
    "height": 1080,
    "fps": 25
  },
  "summary": {
    "total_files": 42,
    "accepted": 36,
    "rejected": 6
  },
  "clips": [
    {
      "clip_id": "clip_001",
      "filename": "C0001.MP4",
      "path": "F:\\Events\\2026-12-Activity\\C0001.MP4",
      "duration_ms": 14200,
      "width": 1920,
      "height": 1080,
      "fps": 25.0,
      "has_audio": true,
      "creation_time": "2026-12-20T09:12:04Z",
      "sharpness_median": 148.5,
      "luma_median": 124.0,
      "status": "ok",
      "reject_reason": null,
      "contact_sheet": "contact_sheets/clip_001.jpg"
    }
  ]
}
```

## 2. `beats.json` (Output of `02_analyze_bgm.py`)

```json
{
  "bgm_path": "F:\\Events\\2026-12-Activity\\bgm.mp3",
  "duration_ms": 92400,
  "tempo_bpm": 120.0,
  "beat_interval_ms": 500,
  "beats_ms": [0, 500, 1000, 1500, 2000],
  "downbeats_ms": [0, 2000, 4000, 6000],
  "sections": [
    {
      "section_id": "sec_01",
      "label": "intro",
      "energy_tier": "low",
      "start_ms": 0,
      "end_ms": 16000,
      "recommended_cut_beats": 4
    },
    {
      "section_id": "sec_02",
      "label": "climax",
      "energy_tier": "high",
      "start_ms": 32000,
      "end_ms": 64000,
      "recommended_cut_beats": 2
    }
  ]
}
```

## 3. `roughcut_edl.json` (Input to `validate_edl.py` and `03_build_jianying_draft.py`)

```json
{
  "project_name": "2026-12-20_活动自动粗剪",
  "canvas": {
    "width": 1920,
    "height": 1080,
    "fps": 25
  },
  "bgm": {
    "path": "F:\\Events\\2026-12-Activity\\bgm.mp3",
    "source_start_ms": 0,
    "duration_ms": 60000,
    "volume": 1.0,
    "fade_in_ms": 500,
    "fade_out_ms": 2000
  },
  "chapters": [
    {
      "chapter_id": "ch_01",
      "title": "01 签到暖场",
      "start_ms": 0,
      "end_ms": 12000
    },
    {
      "chapter_id": "ch_02",
      "title": "02 开幕致辞",
      "start_ms": 12000,
      "end_ms": 28000
    }
  ],
  "main_track": [
    {
      "segment_id": "seg_001",
      "chapter_id": "ch_01",
      "clip_id": "clip_001",
      "path": "F:\\Events\\2026-12-Activity\\C0001.MP4",
      "shot_scale": "wide",
      "note": "会场全景开场",
      "source_start_ms": 1500,
      "source_duration_ms": 4000,
      "target_start_ms": 0,
      "target_duration_ms": 4000,
      "volume": 0.0
    }
  ],
  "backup_track": [
    {
      "segment_id": "bak_001",
      "chapter_id": "ch_01",
      "clip_id": "clip_002",
      "path": "F:\\Events\\2026-12-Activity\\C0002.MP4",
      "shot_scale": "medium",
      "note": "备选签到镜头",
      "source_start_ms": 1000,
      "source_duration_ms": 4000,
      "target_start_ms": 0,
      "target_duration_ms": 4000,
      "volume": 0.0
    }
  ]
}
```

### Key Constraints

1. `main_track` segments must be sorted by `target_start_ms`, strictly non-overlapping, and preferably contiguous (`next.target_start_ms == prev.target_start_ms + prev.target_duration_ms`).
2. Unless speed ramping is explicitly intended, `source_duration_ms` must equal `target_duration_ms`.
3. `volume` on video segments defaults to `0.0` (muted).
4. `bgm.duration_ms` should cover the total timeline duration of `main_track` (or be omitted to default to the `main_track` end time).
5. `backup_track` and `chapters` are optional lists.
