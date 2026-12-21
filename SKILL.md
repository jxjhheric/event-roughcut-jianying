---
name: event-roughcut-jianying
description: Automate post-event video rough-cutting with theme-driven shot selection, BGM beat-syncing, and brand-new JianyingPro (剪映专业版) draft generation on a local Windows/WSL workstation. Use whenever the user asks to rough-cut event footage, organize shooting clips by an event rundown/script, sync cuts to BGM beats (卡点粗剪/活动快剪), or automatically create a JianyingPro draft from local video folders, audio/reference-video BGM, and activity scripts.
---

# event-roughcut-jianying

Automate high-impact local event video rough-cutting from raw footage, a BGM track (or reference video audio), and an event rundown/script, outputting a brand-new, theme-focused, beat-synced JianyingPro (剪映专业版) draft with muted video tracks and canvas settings inherited from the primary footage.

## When to Use

- The user wants to auto rough-cut event filming footage (ceremonies, conferences, outreach activities, workshops, recaps) into a JianyingPro draft.
- The user provides a local footage folder, a selected BGM file (or a reference video whose audio track should be used as BGM), and an event rundown or script (活动流程文稿).
- The user asks for beat-synced editing (音乐卡点剪辑) or wants a structured, editorial-grade JianyingPro timeline before manual fine-tuning.

## Prerequisites (Local Workstation)

Ensure the local Python environment has:

- `ffmpeg` (and `ffprobe` on `PATH`; `01_ingest_footage.py` and `validate_edl.py` automatically fall back to `pymediainfo` if `ffprobe` is absent)
- Python packages: `pyJianYingDraft`, `librosa`, `numpy`, `opencv-python-headless`, `Pillow` (and `pymediainfo` if `ffprobe` is not installed)

If any package is missing, prompt the user or install it before running the pipeline:

```bash
pip install pyJianYingDraft librosa numpy opencv-python-headless Pillow
```

## Core Defaults

- **Audio**: Main/backup video tracks are muted (`volume = 0.0`) by default; only the BGM track plays. Override `volume` per clip in `roughcut_edl.json` only if the user explicitly asks to retain original speech/ambience for specific segments.
- **Canvas**: Width, height, and FPS automatically follow `primary_profile` in `footage_index.json` unless the user specifies another aspect ratio or frame rate.
- **Draft Creation**: Always build a brand-new plaintext draft via `pyJianYingDraft` (do not overwrite an active/locked draft without backing up or naming a separate revision if JianyingPro has it open).

## Workflow

Execute the stages in order. Store all intermediate files (`bgm.m4a`/`bgm.wav`, `footage_index.json`, `beats.json`, `contact_sheets/`, `roughcut_edl.json`) in a dedicated working directory (e.g., `<footage_dir>/_roughcut_work/`).

### Stage 0: Extract Theme Anchors & Prepare BGM

1. **Extract Visual Theme Anchors (主题视觉锚点)** from the event title and rundown BEFORE inspecting clips. List every non-negotiable visual element that proves the cut matches the event theme:
   - **Theme Symbols (主题标识)**: Ceremony banner, LED screen, plaque/nameplate (牌匾/红绸), uniforms/badges (服装/臂章), branded props/equipment.
   - **Named Subjects & Roles (关键人物)**: Every named speaker, leader, or awardee in the rundown (verify each person appears individually; never substitute an audience shot for a named speaker).
   - **Core Ritual Actions (核心动作)**: Unveiling (揭牌), handover/awarding (配发/授牌), pinning/wearing (佩戴), signing/ribbon-cutting, group interaction, closing group photo (集体合影).
2. **Prepare BGM**:
   - If the user provides a video file (e.g. `30s.mp4`) as the BGM source, extract its audio cleanly first with `ffmpeg` (`-vn -c:a copy` to `.m4a` or PCM `.wav`) into `<WORK_DIR>/`.
   - Confirm target cut duration (usually matching the usable BGM length).

### Stage 1: Ingest Footage and Generate Initial Contact Sheets

Run `scripts/01_ingest_footage.py` on the local footage directory to scan metadata, filter corrupt/short/blurry/over- or under-exposed clips, detect the primary video profile, and generate timestamped contact sheets:

```bash
python scripts/01_ingest_footage.py \
  --footage-dir "<FOOTAGE_DIR>" \
  --out-dir "<WORK_DIR>" \
  --min-duration 1.5 \
  --frames-per-clip 6
```

Inspect `<WORK_DIR>/footage_index.json` (`summary` and `primary_profile`). Also inspect contact-sheet contrast/saturation to check whether the camera shot in a **Log / flat picture profile** (e.g. S-Log2/S-Log3); note this early so you can advise the user on Rec.709 color restoration or LUT application.

### Stage 2: Analyze BGM Beats and Musical Structure

Run `scripts/02_analyze_bgm.py` on the prepared BGM file to extract BPM, beat timestamps, downbeats, and energy sections:

```bash
python scripts/02_analyze_bgm.py \
  --bgm "<BGM_PATH>" \
  --out "<WORK_DIR>/beats.json"
```

Inspect `tempo_bpm`, `duration_ms`, `downbeats_ms`, and `sections` (`intro`, `build`, `climax`, `outro`). Map out major **musical phrase boundaries** (every 4 or 8 bars) so chapter transitions and hero climax shots land cleanly on strong downbeats.

### Stage 3: Theme-Driven Shot Selection & Precision Screening

Do **not** select final in/out points solely from 4–6 sparse thumbnails—long clips often hide the best 2–4 seconds or contain foreground occlusions between sampled frames. Use a two-pass inspection:

1. **Pass 1 — Chapter Mapping**:
   - Group accepted clips by rundown chapters using `creation_time` order and contact sheets.
   - Check off every **Theme Visual Anchor** from Stage 0 against candidate clips. If a required person, plaque, or action is missing from initial thumbnails, mark those clips for dense inspection.
2. **Pass 2 — Dense Frame Verification (Mandatory for Selected Main-Track Clips)**:
   - For every candidate clip (especially clips >8s, speeches, and core ceremonies), inspect a dense frame strip (approx. `1–2 fps` across candidate windows via `ffmpeg` / OpenCV) and verify **four strict criteria** for the exact `[source_start_ms, source_start_ms + source_duration_ms]` window:
     1. **Thematic & Subject Accuracy (主题与人物精准匹配)**: Confirm the exact named speaker, logo/plaque legibility, or equipment detail is clearly visible and unobstructed. Never infer speaker identity from filename order alone.
     2. **Action Completeness (核心动作完整闭环)**: Ritual shots (揭牌、授牌、佩戴、交接) must capture the complete arc (`起势 -> 动作峰值 -> 定格/掌声`), never cutting mid-gesture.
     3. **Motion Stability (稳定性与运镜筛选)**: Avoid sudden handheld bumps, whip-pans, start/stop camera shake (keep >=200–500ms margin from clip edges when possible), and focus hunting. Prefer locked shots or smooth intentional push/pan motion.
     4. **Clean Composition (无遮挡干扰)**: Reject ranges where bystanders, backs of heads, or other cameras walk across the foreground blocking the subject.

### Stage 4: Editorial Architecture, Beat-Synced EDL & Validation

Build `<WORK_DIR>/roughcut_edl.json` strictly following `references/edl_schema.md`, applying event quick-cut editorial craft:

#### 1. Narrative Arc & Pacing Grammar (叙事结构与剪辑句式)
- **Opening Hook (开篇定调, first 1–2 cuts)**: Immediately establish event theme and scale—combine venue/banner/plaque/formation visuals rather than an aimless static waiting shot.
- **Tension-Weighted Time Budget (按视觉张力分配时长)**: Do not divide seconds mechanically equally across rundown items. Give peak ceremonies and dynamic interactions breathing room; compress static talking-head speeches in short highlight films (typically 2–4s per speaker).
- **Anti-Repetition & Reaction Intercuts (景别交替与反打语法)**:
  - Never place consecutive shots from the exact same camera angle and shot scale back-to-back.
  - Pair speech segments with **Speaker Medium/Close-up → Audience/Leader Reaction (`反打`) or Stage Wide**.
  - Build micro-sequences in activity/tour chapters: `环境互动全景 → 操作/交流中景 → 徽章/装备/神态特写`.
- **Thematic Closing Anchor (强主题落点收尾)**: Always end on a resonant closing image (collective group photo with plaque/banner, applause, team salute, or hero emblem) timed to the BGM outro—never end mid-walk or on a random transition shot.

#### 2. Musical Phrasing & Frame-Grid Alignment (乐句呼吸与帧网格对齐)
- **Phrase-Aware Cutting**: Anchor chapter transitions and hero moments on `downbeats_ms`. Contrast cut lengths across phrases for momentum (e.g., `4-beat establish -> 4-beat action -> 2-beat detail -> 2-beat reaction`) instead of monotonous identical durations:
  - Low energy (`intro`, `outro`): **4 or 8 beats** (~2.0s–4.5s)
  - Medium energy (`build`): **2 or 4 beats** (~1.2s–2.5s)
  - High energy (`climax`): **1 or 2 beats** (~0.5s–1.5s)
- **Frame-Grid Snap (工程帧对齐)**: Round every `source_start_ms`, `source_duration_ms`, `target_start_ms`, and `target_duration_ms` to exact integer multiples of the canvas frame duration (`round(ms / frame_ms) * frame_ms`, e.g., multiples of `40ms` at 25fps) while keeping cuts within `<= 40–60ms` of target beats. Maintain `source_duration_ms == target_duration_ms` and contiguous `main_track` timing (`next.target_start_ms == prev.target_start_ms + prev.target_duration_ms`).
- **Backup Track**: Place clean runner-up angles (e.g. alternate speech framing or extra B-roll) in `backup_track` so the human editor can swap effortlessly in JianyingPro.

#### 3. Validate Before Exporting

```bash
python scripts/validate_edl.py \
  --edl "<WORK_DIR>/roughcut_edl.json" \
  --footage-index "<WORK_DIR>/footage_index.json" \
  --beats "<WORK_DIR>/beats.json"
```

Fix any reported errors until `validate_edl.py` exits with code `0`.

Present a concise Markdown shot-list table (Chapter, Timeline Range, Clip Name, Shot Scale & Visual Content, In/Out, Beat Offset) to the user for quick review before Stage 5, unless the user explicitly requested direct draft generation.

### Stage 5: Generate JianyingPro Draft & Self-Check

Run `scripts/03_build_jianying_draft.py`:

```bash
python scripts/03_build_jianying_draft.py \
  --edl "<WORK_DIR>/roughcut_edl.json" \
  --drafts-dir "<JIANYING_DRAFTS_DIR>" \
  --overwrite
```

Post-build verification before reporting completion:
- Confirm the generated draft folder contains `draft_content.json` and `draft_meta_info.json`, all referenced media and BGM paths exist and use Windows paths (`D:\...`), and total timeline duration / BGM fade-out match cleanly.
- If the raw clips were shot in a Log/flat profile, remind the user (or note whether a Rec.709 conversion/LUT is recommended) so colors match broadcast standards.
- Remind the user to restart JianyingPro (or enter and exit an existing draft) if the new draft does not immediately refresh in the home list.

## Gotchas

- **Sparse Contact-Sheet Blind Spots**: 4–6 thumbnails per clip cannot reliably catch brief foreground obstructions, mid-clip whip-pans, or distinguish two different speakers on the same stage. Always verify selected ranges with dense frames before locking the EDL.
- **Frame Rounding Drift**: Unaligned millisecond timestamps (e.g. `1231ms` on a `25fps` timeline) can cause subtle 1-frame gaps or rounding drift inside JianyingPro. Always snap EDL timestamps to the canvas frame grid (`40ms` for 25fps, `33/34ms` for 30fps).
- **WSL vs Windows Paths**: JianyingPro on Windows requires Windows paths (`F:\...`) inside `draft_content.json`. Under WSL, `03_build_jianying_draft.py` converts `/mnt/<drive>/...` automatically in `--path-mode auto`; under native Windows Python, pass `--path-mode native` or standard Windows paths and double-check backslash escaping in JSON.
- **JianyingPro Draft Lock**: If JianyingPro currently has a draft open, overwriting its folder may conflict with lock files or auto-save. Write to a new draft name (e.g. `_精剪版`) or ensure JianyingPro is closed first.
- **VFR & Short Clips**: Never exceed `clip.duration_ms` (`source_start_ms + source_duration_ms <= clip.duration_ms`). If a clip is shorter than a 4-beat window, either pick a longer clip or split the phrase into two 2-beat cuts.
- **Chapter Marker Track**: `chapter_markers` is an editorial guide text track near the top of the frame (`transform_y=0.82`); remind the user they can mute or delete it before final export.
