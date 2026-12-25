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
2. **Pass 2 — Quantitative Screening + Dense Frame Verification (Mandatory for Selected Main-Track Clips)**:
   - Do **not** rely on ingest-time whole-clip median sharpness or sparse thumbnails. Within each candidate clip, slide candidate windows and compute per-window stability & sharpness metrics with OpenCV (`pyramid` / Farneback or sparse Lucas–Kanade optical flow on a downscaled grayscale frame):
     - **Motion metrics**: median optical-flow displacement speed (`spd_med`), 95th-percentile speed (`spd_p95`), acceleration p95 (`acc_p95`), and camera direction coherence. Reject whip-pans (`甩镜`, high `spd_med`/`spd_p95` or brief violent spikes), sudden handheld bumps (`acc_max` spikes), and start/stop shake.
     - **Sharpness metrics**: mean/median Laplacian variance (`lap_abs`) and relative retention against the clip's sharp baseline (`lap_min_rel = min_lap_in_window / clip_sharp_lap`). Reject chronically soft/out-of-focus source clips outright (whole-file median Laplacian far below clear peers), and reject windows whose sharpness drops mid-segment (`lap_min_rel < ~0.85–0.90` or sudden focus-hunting dips) or end on a defocus/black box interior.
     - Trim out the first/last unstable or defocus settling frames of each camera move so only the steady, sharp plateau is used.
   - For **every** locked main-track window, inspect a dense frame strip of **at least 5 evenly spaced frames (head, 25%, 50%, 75%, tail — or denser for <=1.5s shots)** via OpenCV / `ffmpeg`, and verify **five strict criteria** for the exact `[source_start_ms, source_start_ms + source_duration_ms]` interval:
     1. **Thematic & Subject Accuracy (主题与人物精准匹配)**: Confirm the exact named speaker, logo/plaque legibility, or equipment detail is clearly visible and unobstructed. Never infer speaker identity from filename order alone. Double-check shot-scale labels (`wide`/`medium`/`closeup`) match what is actually framed.
     2. **Action Completeness (核心动作完整闭环)**: Ritual shots (揭牌、授牌、佩戴、交接) must capture the complete arc (`起势 -> 动作峰值 -> 定格/微笑`), and interactive/game actions (戴头盔、钻箱探头与缩回、开箱查看) must preserve their micro-closure. Reject truncated states: hands already dropping after the raised-hand peak, a gesture cut mid-way, or an incomplete camera move.
     3. **Motion Stability (稳定性与运镜筛选)**: Confirm visually what the metrics flagged—no whip-pans, handheld bumps, or start/stop shake. Prefer locked tripod shots or smooth, complete push/pan motions with >=200–500ms margin from clip edges when possible.
     4. **Sharp & Focus-Stable Throughout (全程清晰不虚焦)**: Verify legibility (signage text, faces, prop details) at full resolution on the strip frames, not just thumbnail brightness—especially for school nameplates, plaques, and PPT props.
     5. **Clean Composition (无遮挡与干扰边界)**: Reject ranges where bystanders, backs of heads, foreground hands, or other cameras cross in and block the key subject/prop. Check the **tail frame explicitly** for late intrusions (e.g., a head entering near the end of a demo—cut before the intrusion timestamp). Avoid shooting the inside of an opaque box/prop (dark/empty dead frames).

### Stage 4: Editorial Architecture, Beat-Synced EDL & Validation

Build `<WORK_DIR>/roughcut_edl.json` strictly following `references/edl_schema.md`, applying event quick-cut editorial craft:

#### 1. Narrative Arc & Pacing Grammar (叙事结构与剪辑句式)
- **Opening Hook (开篇定调, first 1–2 cuts)**: Immediately establish event theme and scale—combine venue/banner/plaque/formation visuals rather than an aimless static waiting shot.
- **Tension-Weighted Time Budget (按视觉张力分配时长)**: Do not divide seconds mechanically equally across rundown items. Give peak ceremonies and dynamic interactions breathing room; compress static talking-head speeches in short highlight films (typically 2–4s per speaker).
- **Anti-Repetition & Reaction Intercuts (景别交替与反打语法)**:
  - Never place consecutive shots from the exact same camera angle and shot scale back-to-back.
  - Pair speech segments with **Speaker Medium/Close-up → Audience/Leader Reaction (`反打`) or Stage Wide**.
  - Build micro-sequences in activity/tour chapters: `环境互动全景 → 操作/交流中景 → 徽章/装备/神态特写`.
  - **Zero Source Overlap & Setup Uniqueness (同源区间零重叠与机位去重)**: Programmatically assert that for each `clip_id`, all main-track `[source_start_ms, source_start_ms + source_duration_ms)` ranges are pairwise non-overlapping. Avoid repeatedly cutting back to the same tripod setup/framing across different chapters unless it shows a genuinely distinct action; if several source files cover the identical static speaker setup, use only the strongest 1–2 windows and vary with audience reactions, props, and close-ups. Also order a multi-shot demo/game sequence in **causal/chronological action order** (e.g., prop wide → participant experience → operator reveal/check → closing explanation) so the audience can follow cause and effect.
  - **Final Visual Storyboard Check**: Before or after draft build, extract the midpoint (and if in doubt, head/tail) frame of every locked main-track segment into a numbered storyboard grid and inspect it once for composition, sharpness, label accuracy, and repeated angles.
- **Thematic Closing Anchor (强主题落点收尾)**: Always end on a resonant closing image (collective group photo with plaque/banner, applause, team salute, or hero emblem) timed to the BGM outro—never end mid-walk or on a random transition shot.

#### 2. Musical Phrasing & Frame-Grid Alignment (乐句呼吸与帧网格对齐)
- **Phrase-Aware Cutting**: Anchor chapter transitions and hero moments on `downbeats_ms`. Contrast cut lengths across phrases for momentum (e.g., `4-beat establish -> 4-beat action -> 2-beat detail -> 2-beat reaction`) instead of monotonous identical durations:
  - Low energy (`intro`, `outro`): **4 or 8 beats** (~2.0s–4.5s)
  - Medium energy (`build`): **2 or 4 beats** (~1.2s–2.5s)
  - High energy (`climax`): **1 or 2 beats** (~0.5s–1.5s)
- **Frame-Grid Snap (工程帧对齐)**: Round every `source_start_ms`, `source_duration_ms`, `target_start_ms`, and `target_duration_ms` to exact integer multiples of the canvas frame duration (`round(ms / frame_ms) * frame_ms`, e.g., multiples of `40ms` at 25fps) while keeping cuts within `<= 40–60ms` of target beats. Whenever possible, choose beat subdivisions that are themselves exact integer multiples of the frame duration (e.g., at 25fps + 100 BPM, `600ms` or `1200ms` shot lengths satisfy both the 600ms beat grid and the 40ms frame grid with 0ms offset). Maintain `source_duration_ms == target_duration_ms` and contiguous `main_track` timing (`next.target_start_ms == prev.target_start_ms + prev.target_duration_ms`).
- **Backup Track**: Record clean runner-up angles (e.g. alternate speech framing or extra B-roll) in the EDL's `backup_track` (with non-overlapping target ranges) for editorial reference. However, `03_build_jianying_draft.py` places `backup_video` **above** `main_video`, so overlapping backup segments **visually cover and replace the main picture in JianyingPro preview/export**. For a clean, directly previewable revision, build with `--skip-backup-track` (and `--skip-chapter-markers` if the user wants no editorial text overlays on screen).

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
- Verify in `draft_content.json` that `main_video` `target_timerange` values are contiguous from `0` with exact requested total microseconds, every `source_timerange`/`target_timerange` start and duration is an integer multiple of the frame duration in microseconds (e.g. `40000` at 25fps), muted video segments have `volume == 0`, and when BGM is omitted (`"bgm": {}`) there are no BGM audio segments/materials.
- If the raw clips were shot in a Log/flat profile, remind the user (or note whether a Rec.709 conversion/LUT is recommended) so colors match broadcast standards.
- Remind the user to restart JianyingPro (or enter and exit an existing draft) if the new draft does not immediately refresh in the home list.

## Gotchas

- **Sparse Contact-Sheet Blind Spots**: 4–6 thumbnails per clip cannot reliably catch brief foreground obstructions, mid-clip whip-pans, or distinguish two different speakers on the same stage. Always verify selected ranges with dense frames before locking the EDL.
- **Whole-Clip Median Sharpness Illusion**: A clip with a decent average Laplacian score can still contain 1–3s of severe defocus, focus hunting, or dark interior framing, and vice versa. Score sharpness and optical-flow stability **per candidate window** (`lap_min_rel`, `spd_p95`, `acc_p95`), then verify 5-frame strips at native sharpness.
- **Half-Action Traps**: In Q&A or demo footage, the best pose (hands raised, strap tightened, head peeking out) often lasts only ~1–1.5s before hands drop or heads withdraw awkwardly. Find the exact peak sub-window rather than padding to a longer generic duration, and cut strictly before late foreground intrusions.
- **Backup Track Covers Main Track**: Because `backup_video` sits above `main_video`, leaving overlapping backup clips enabled makes JianyingPro play the runner-up shots instead of your curated main track. Use `--skip-backup-track` on clean revision drafts.
- **Frame Rounding Drift**: Unaligned millisecond timestamps (e.g. `1231ms` on a `25fps` timeline) can cause subtle 1-frame gaps or rounding drift inside JianyingPro. Always snap EDL timestamps to the canvas frame grid (`40ms` for 25fps, `33/34ms` for 30fps).
- **WSL vs Windows Paths**: JianyingPro on Windows requires Windows paths (`F:\...`) inside `draft_content.json`. Under WSL, `03_build_jianying_draft.py` converts `/mnt/<drive>/...` automatically in `--path-mode auto`; under native Windows Python, pass `--path-mode native` or standard Windows paths and double-check backslash escaping in JSON.
- **JianyingPro Draft Lock**: If JianyingPro currently has a draft open, overwriting its folder may conflict with lock files or auto-save. Write to a new draft name (e.g. `_精剪版`) or ensure JianyingPro is closed first.
- **VFR & Short Clips**: Never exceed `clip.duration_ms` (`source_start_ms + source_duration_ms <= clip.duration_ms`). If a clip is shorter than a 4-beat window, either pick a longer clip or split the phrase into two 2-beat cuts.
- **Chapter Marker Track**: `chapter_markers` is an editorial guide text track near the top of the frame (`transform_y=0.82`); remind the user they can mute or delete it before final export.
