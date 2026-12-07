---
name: icloud-person-backup
description: Finds every photo and video of a specific person or child in a macOS iCloud Photos library using SQLite face/temporal-video clustering plus two-pass multimodal visual inspection (image look), names each file yyyy-mm-dd-person-event based on album/location context or visual scene description, and backs up originals organized into yyyy/mm/dd folders on Google Drive with disk-space guardrails and upload verification. Use when the user asks to organize or back up iCloud Photos for a child or family member (e.g., 姆姆), visually scan/image-look missed photos or videos, rename photos by date and event/scene, or sync Photos to Google Drive.
---

# iCloud Person Backup (`image look` + Event Naming + Google Drive)

Back up every photo and video of a target person from a macOS iCloud Photos library—even when iCloud "Optimize Mac Storage" is enabled, clusters are unmerged, or Apple Photos missed back-of-head, side-profile, newborn, and video-frame shots—rename each asset `yyyy-mm-dd-<name>-<event-name>`, and organize originals into `yyyy/mm/dd/` on Google Drive.

Set `SKILL` to the **"Base directory for this skill"** injected for this skill, and choose a working directory `WORKDIR` (e.g. `~/iCloud-Photo-Backup/<person>`) outside Google Drive.

## Prerequisites

- macOS with **Photos.app** signed in to iCloud Photos (local thumbnails live under `~/Pictures/Photos Library.photoslibrary/resources/derivatives/` without downloading originals).
- **Terminal / Agent host has Full Disk Access** (needed to read `Photos.sqlite` and export via Photos).
- **`uv`** installed (`brew install uv`) and **`ffmpeg`** (`brew install ffmpeg`, for Step 6 video highlight filmstrips & audio RMS scanning). All Python dependencies (`osxphotos`, `pillow`) run on demand via `uv run --with pillow --with osxphotos`.
- **Google Drive for Desktop** mounted under `~/Library/CloudStorage/GoogleDrive-*/我的雲端硬碟` (or `My Drive`).
- Free disk space awareness: `osxphotos --download-missing` caches originals into `Photos Library.photoslibrary/originals/` AND writes copies to Google Drive (~2× size). `run_backup.py` enforces an automatic `< 25 GiB` disk guardrail.

---

## Step 1: Discover Person Clusters & Google Drive Mount

Run `discover_person.py` with the target person's name, optional aliases, and optional birth/start date (critical for catching unmerged newborn/infant clusters):

```bash
uv run --with pillow python "$SKILL/scripts/discover_person.py" \
  --person "<name>" \
  --aliases "<alias1,alias2>" \
  --start-date "<YYYY-MM-DD>" \
  --workdir "$WORKDIR"
```

1. Inspect `<workdir>/discovery/top_clusters.jpg` (and `early_clusters.jpg` if present) with `read_file` alongside the terminal output.
2. Confirm with the user (or identify directly) which `ZPERSON` cluster IDs belong to the target person (`--person-ids`), optional family reference IDs (`--family-ids`, e.g. parents), explicit albums (`--explicit-albums`), and the destination folder inside the detected Google Drive mount (`--dest`).
3. Write `<workdir>/target_config.json`:

```bash
uv run --with pillow python "$SKILL/scripts/discover_person.py" \
  --person "<name>" \
  --aliases "<alias1,alias2>" \
  --start-date "<YYYY-MM-DD>" \
  --workdir "$WORKDIR" \
  --write-config \
  --person-ids "<id1,id2>" \
  --family-ids "<fid1,fid2>" \
  --explicit-albums "<aid1,aid2>" \
  --dest "<google_drive_folder>"
```

---

## Step 2: Build Core Plan A, Plan B Candidate Pool & Reference Sheet

Run `build_candidates.py`:

```bash
uv run --with pillow --with osxphotos python "$SKILL/scripts/build_candidates.py" \
  --config "$WORKDIR/target_config.json"
```

This builds:
- **Core Plan A** (`core_plan_a.json`): queries BOTH `ZPERSONFORFACE` AND `ZPERSONFORTEMPORALDETECTEDFACES` (catching videos missed by static face queries) plus explicit albums.
- **Plan B Candidate Pool** (`candidates.json` + chronological 5×5 `pass1_sheets/sheet_*.jpg`): unions 6 recall pools since `start_date`—early window, auto-discovered high-overlap albums, all remaining videos, `±30 min` temporal proximity, any detected face, and scene-labeled person/child photos without faces.
- **Reference Sheet** (`image_look/ref_person_family.jpg`): 3×3 age-progression grid + family reference.

**Verify visually** by reading `image_look/ref_person_family.jpg` and `image_look/pass1_sheets/sheet_001.jpg` before running visual scans.

---

## Step 3: Two-Pass `image look` Visual Scan

See [references/workflow_prompts.md](references/workflow_prompts.md) for the exact `run_workflow` scripts (Antigravity) and batch subagent instructions (Claude Code).

1. **Pass 1 (Coarse High-Recall Scan)**:
   - Process `pass1_sheets/sheet_*.jpg` in batches of 10 sheets (with `ref_person_family.jpg` as anchor), writing `<workdir>/image_look/pass1_results/batch_XX.json`.
   - Flag `"high"` for clear matches and `"maybe"` for back-of-head, side-profile, masked, distant, or ambiguous video frames.
2. **Build Pass 2 Zoomed 2×2 Sheets**:
   ```bash
   uv run --with pillow python "$SKILL/scripts/build_pass2_sheets.py" --config "$WORKDIR/target_config.json"
   ```
   Check the printed recall rate; if `>50%` or `<1%`, pause and inspect Pass 1 output before proceeding.
3. **Pass 2 (Zoomed High-Precision Verification)**:
   - Process `pass2_sheets/zsheet_*.jpg` in batches of 10 zoomed sheets, writing strict binary `"yes"`/`"no"` verdicts to `<workdir>/image_look/pass2_results/zbatch_XX.json`.

---

## Step 4: Event & Scene Naming (`yyyy-mm-dd-<name>-<event-name>`)

1. Merge confirmed Core + Plan B assets, enrich with album and place metadata, and render chronological 5×5 naming sheets:
   ```bash
   uv run --with pillow --with osxphotos python "$SKILL/scripts/build_naming_sheets.py" \
     --config "$WORKDIR/target_config.json"
   ```
2. **Pass 3 (Event/Scene Naming)**:
   - Follow [references/workflow_prompts.md](references/workflow_prompts.md) to process `naming_sheets/nsheet_*.jpg` alongside per-cell `albums` and `place_name` from `naming_sheet_map.json`, writing `image_look/naming_results/nbatch_XX.json`.
   - Use known event names when clear from album/place/scene (e.g. `京都神社散步`, `過年合照`); when uncertain, describe concisely what is happening in the frame (e.g. `公園盪鞦韆`, `客廳玩積木`, `粉紅包巾睡覺`). Keep consecutive shots of the same moment identical so collision suffixes (`-01`, `-02`) stay grouped.
3. Finalize `event_names.json`, `final_audit.json`, spot-check sheet, and split `uuids_v2/*.txt` export batches:
   ```bash
   uv run --with pillow python "$SKILL/scripts/finalize_manifest.py" \
     --config "$WORKDIR/target_config.json"
   ```
4. **Spot-check visually** by calling `read_file` on `<workdir>/image_look/spotcheck_plan_b_additions.jpg` to confirm both Plan B precision and event naming quality.

---

## Step 5: Export to Google Drive & Verify Uploads

Run `run_backup.py`:

```bash
python3 "$SKILL/scripts/run_backup.py" --config "$WORKDIR/target_config.json"
```

Key guarantees built into `run_backup.py`:
- **Folder & Filename Layout**: exports to `<dest>/yyyy/mm/dd/yyyy-mm-dd-<name>-<event-name>[-NN].ext` via `filename_template.py`.
- **Database Isolation**: stores `osxphotos_export.db` inside `$WORKDIR`, never inside Google Drive.
- **Photo-First Ordering & Resumability**: exports photo batches across all years first, then `<= 6 GB` video chunks; uses `--download-missing --update --retry 3`.
- **Disk-Space Guardrail (`exit 42`)**: checks `df` before every batch and exits cleanly with code `42` if free space drops below `max(25 GiB, batch_gb * 2.1 + 15 GiB)`. Never deletes originals from `Photos Library.photoslibrary`.

After export completes (or when a disk guardrail pause occurs), verify Google Drive upload status read-only:

```bash
python3 "$SKILL/scripts/verify_drive_uploads.py" \
  --dest "<google_drive_folder>" \
  --out "$WORKDIR/drive_verification.json"
```

Only treat files with `isUploaded = 1`, `isUploading = 0`, and matching DriveFS `metadata_sqlite_db` size (`trashed = 0`) as safely backed up in Google Drive.

---

## Step 6: Video Highlight Timestamps (`_精華秒數_mmss-mmss_`)

After videos are materialized in Google Drive (and after `run_backup.py` finishes so `osxphotos_export.db` is idle), tag every true video (excluding Live Photo `.mov` companions that have a sibling image with the same stem) with its best highlight window `_精華秒數_mmss-mmss_`:

1. **Generate Filmstrips & Audio RMS Peaks**:
   ```bash
   uv run --with pillow python "$SKILL/scripts/build_video_filmstrips.py" \
     --dest "<google_drive_folder>" \
     --workdir "$WORKDIR"
   ```
   - Automatically skips Live Photo `.mov` companions, already-tagged videos, evicted cloud stubs (`st_blocks == 0`), and tiny `< 10240` byte Apple edit metadata stubs (`moov` metadata without media).
   - Videos `<= 7.5s` auto-tag as `0000-<len>` in `video_highlights/short_auto.json`.
   - Videos `> 7.5s` produce 4×4 (`<= 45s`) or 5×5 (`> 45s`) timestamped filmstrips (`#01 MM:SS`) plus loudest 1-second audio RMS hints in `video_highlights/filmstrip_map.json`.
2. **Pass 4 (Pick Best Highlight Range)**:
   - Follow [references/workflow_prompts.md](references/workflow_prompts.md) to inspect each filmstrip JPEG alongside audio peaks and output `{vid_id, start_sec, end_sec, reason}` to `video_highlights/results/vbatch_XXX.json`.
3. **Preview & Apply In-Place Rename**:
   ```bash
   python3 "$SKILL/scripts/apply_video_highlights.py" --workdir "$WORKDIR" --dry-run
   python3 "$SKILL/scripts/apply_video_highlights.py" --workdir "$WORKDIR"
   ```
   - Safely skips Live Photo `.mov` companions and already-tagged videos; renames true videos in-place (e.g. `2024-03-09-姆姆-客廳玩塑膠椅-04_精華秒數_0006-0014_.MOV`), then re-run `verify_drive_uploads.py` to confirm cloud sync.

---

## Step 7: Reclaim Local Disk Space (Drive Cache Eviction & Scratch Cleanup)

Between rolling batches (when free disk space drops under ~35 GiB) and after the backup completes:

1. **Evict Verified Google Drive Local Cache**:
   ```bash
   python3 "$SKILL/scripts/verify_drive_uploads.py" \
     --dest "<google_drive_folder>" \
     --out "$WORKDIR/drive_verification.json"
   python3 "$SKILL/scripts/evict_verified_drive_cache.py" \
     --verification "$WORKDIR/drive_verification.json"
   ```
   - Uses Apple's documented `FileManager.default.evictUbiquitousItem(at:)` API across parallel workers (largest files first) to free local FileProvider copies ONLY after `verify_drive_uploads.py` confirms `isUploaded == 1`, `isUploading == 0`, and matching DriveFS byte sizes.
   - By default (`--require-video-highlighted`), true videos are evicted only after `_精華秒數_mmss-mmss_` has been applied; Live Photo `.mov` companions and photos can be evicted immediately once verified uploaded.
   - Never delete files inside `~/Pictures/Photos Library.photoslibrary/originals/` directly—let macOS Optimize Mac Storage manage Photos' own local cache.
2. **Proactively Remove Temporary Contact Sheets & Filmstrips**:
   - Once Pass 1/2/3 results are committed to `final_audit.json`, delete `$WORKDIR/image_look/pass1_sheets/`, `$WORKDIR/image_look/pass2_sheets/`, and `$WORKDIR/image_look/naming_sheets/`.
   - After `apply_video_highlights.py` renames each batch/wave, remove `$WORKDIR/video_highlights/filmstrips/*.jpg`. Keep audit JSONs, `osxphotos_export.db`, and `reports/` for future resumability.
