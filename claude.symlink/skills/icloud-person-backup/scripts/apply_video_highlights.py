#!/usr/bin/env python3
"""
Step 6.3 (Portable): Apply _精華秒數_mmss-mmss_ video highlight ranges in-place.
Protects Live Photo .mov companions and avoids double-tagging.
"""

import argparse
import json
import os
import re
import time
from pathlib import Path

IMAGE_EXTS = {".heic", ".jpg", ".jpeg", ".png", ".webp", ".dng", ".raw", ".gif", ".tif", ".tiff"}
HIGHLIGHT_RE = re.compile(r"_精華秒數_\d{4}-\d{4}_")


def has_sibling_image(video_path: Path) -> bool:
    stem_l = video_path.stem.lower()
    for p in video_path.parent.iterdir():
        if p == video_path or p.name.startswith(".") or not p.is_file():
            continue
        if p.stem.lower() == stem_l and p.suffix.lower() in IMAGE_EXTS:
            return True
    return False


def to_mmss(sec: int) -> str:
    sec = max(0, sec)
    return f"{sec // 60:02d}{sec % 60:02d}"


def main():
    parser = argparse.ArgumentParser(description="Rename videos in-place with _精華秒數_mmss-mmss_ suffix.")
    parser.add_argument("--workdir", required=True, help="Working directory containing video_highlights/")
    parser.add_argument("--dry-run", action="store_true", help="Preview renames without modifying files")
    args = parser.parse_args()

    workdir = Path(args.workdir).expanduser().resolve()
    vh_dir = workdir / "video_highlights"
    short_path = vh_dir / "short_auto.json"
    map_path = vh_dir / "filmstrip_map.json"
    results_dir = vh_dir / "results"
    applied_path = vh_dir / "applied_highlights.json"

    short_auto = json.loads(short_path.read_text(encoding="utf-8")) if short_path.exists() else {}
    fmap = json.loads(map_path.read_text(encoding="utf-8")) if map_path.exists() else {}
    applied = json.loads(applied_path.read_text(encoding="utf-8")) if applied_path.exists() else []

    # Collect all verdicts from results/vbatch_*.json
    verdicts = {}
    if results_dir.is_dir():
        for rf in sorted(results_dir.glob("*.json")):
            data = json.loads(rf.read_text(encoding="utf-8"))
            for item in data.get("verdicts", []):
                vid_id = str(item.get("vid_id", "")).strip()
                if vid_id:
                    verdicts[vid_id] = item

    # Combine short_auto + fmap verdicts
    pending = []
    for vid_id, info in short_auto.items():
        pending.append((
            vid_id,
            Path(info["source_path"]),
            float(info["duration_sec"]),
            int(info["start_sec"]),
            int(info["end_sec"]),
            str(info.get("reason", "短片全段精華")),
        ))
    for vid_id, info in fmap.items():
        if vid_id not in verdicts:
            continue
        v = verdicts[vid_id]
        pending.append((
            vid_id,
            Path(info["source_path"]),
            float(info["duration_sec"]),
            int(v["start_sec"]),
            int(v["end_sec"]),
            str(v.get("reason", "")),
        ))

    renamed = []
    skipped_missing = 0
    skipped_already = 0
    skipped_live = 0
    skipped_exists = 0

    for vid_id, old_path, dur, raw_s, raw_e, reason in pending:
        if not old_path.exists():
            skipped_missing += 1
            continue
        if HIGHLIGHT_RE.search(old_path.stem):
            skipped_already += 1
            continue
        if has_sibling_image(old_path):
            skipped_live += 1
            continue

        max_end = max(1, int(round(dur)))
        s = max(0, min(raw_s, max(0, max_end - 1)))
        e = max(s + 1, min(raw_e, max_end))
        mmss_range = f"{to_mmss(s)}-{to_mmss(e)}"
        new_path = old_path.with_name(f"{old_path.stem}_精華秒數_{mmss_range}_{old_path.suffix}")
        if new_path.exists():
            skipped_exists += 1
            continue

        if not args.dry_run:
            os.rename(old_path, new_path)

        rec = {
            "vid_id": vid_id,
            "old_path": str(old_path),
            "new_path": str(new_path),
            "duration_sec": round(dur, 2),
            "start_sec": s,
            "end_sec": e,
            "mmss_range": mmss_range,
            "reason": reason,
            "applied_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        renamed.append(rec)
        if not args.dry_run:
            applied.append(rec)

    if not args.dry_run:
        applied_path.write_text(json.dumps(applied, ensure_ascii=False, indent=2), encoding="utf-8")

    mode = "DRY-RUN" if args.dry_run else "APPLIED"
    print(
        f"[{mode}] Renamed: {len(renamed)} | skipped: missing={skipped_missing}, "
        f"already_tagged={skipped_already}, live_photo={skipped_live}, dest_exists={skipped_exists}",
        flush=True,
    )
    for rec in renamed[:8]:
        print(f"  {Path(rec['old_path']).name} -> {Path(rec['new_path']).name} ({rec['reason']})")


if __name__ == "__main__":
    main()
