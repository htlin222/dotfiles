#!/usr/bin/env python3
"""
Step 6.1 (Portable): Scan materialized true videos (skipping Live Photo .mov companions),
extract evenly spaced frame filmstrips + 1-sec audio RMS peaks, and prepare Pass 4 highlight review.
"""

import argparse
import hashlib
import io
import json
import math
import os
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

VIDEO_EXTS = {".mov", ".mp4", ".m4v"}
IMAGE_EXTS = {".heic", ".jpg", ".jpeg", ".png", ".webp", ".dng", ".raw", ".gif", ".tif", ".tiff"}
HIGHLIGHT_RE = re.compile(r"_精華秒數_\d{4}-\d{4}_")


def load_font(size: int):
    for fp in [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ]:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def format_mm_ss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60:02d}:{s % 60:02d}"


def has_sibling_image(video_path: Path) -> bool:
    stem_l = video_path.stem.lower()
    for p in video_path.parent.iterdir():
        if p == video_path or p.name.startswith(".") or not p.is_file():
            continue
        if p.stem.lower() == stem_l and p.suffix.lower() in IMAGE_EXTS:
            return True
    return False


def probe_duration(video_path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(f"ffprobe failed on {video_path}: {res.stderr.strip()}")
    return float(res.stdout.strip())


def extract_audio_peaks(video_path: Path) -> list[str]:
    res = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(video_path),
            "-vn", "-af", "asetnsamples=48000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    samples = []
    cur_t = None
    for line in res.stdout.splitlines():
        m_t = re.search(r"pts_time:([0-9.]+)", line)
        if m_t:
            cur_t = float(m_t.group(1))
            continue
        m_rms = re.search(r"RMS_level=([-0-9.infINF]+)", line)
        if m_rms and cur_t is not None:
            val_str = m_rms.group(1)
            if "inf" not in val_str.lower():
                try:
                    db = float(val_str)
                    if -90.0 < db <= 0.0:
                        samples.append((db, cur_t))
                except ValueError:
                    pass
    samples.sort(key=lambda x: x[0], reverse=True)
    picked = []
    for db, t in samples:
        if all(abs(t - pt) >= 2.0 for _, pt in picked):
            picked.append((db, t))
        if len(picked) >= 2:
            break
    return [f"{format_mm_ss(t)} ({db:.0f}dB)" for db, t in picked]


def extract_frame_jpeg(video_path: Path, t_sec: float) -> bytes | None:
    for attempt_t in [t_sec, max(0.0, t_sec - 0.8), 0.0]:
        res = subprocess.run(
            [
                "ffmpeg", "-v", "error",
                "-ss", f"{attempt_t:.3f}",
                "-i", str(video_path),
                "-frames:v", "1", "-q:v", "3",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-",
            ],
            capture_output=True,
            timeout=20,
        )
        if res.returncode == 0 and res.stdout:
            return res.stdout
    return None


def build_filmstrip(video_path: Path, duration_sec: float, out_jpg: Path, font) -> int:
    if duration_sec <= 45.0:
        cols, rows, tile_w, tile_h = 4, 4, 400, 300
    else:
        cols, rows, tile_w, tile_h = 5, 5, 300, 300

    n_frames = cols * rows
    banner_h = 24
    start_t = min(0.2, duration_sec * 0.05)
    end_t = max(start_t + 0.1, duration_sec - 0.3)
    timestamps = [
        start_t + (end_t - start_t) * (i / max(1, n_frames - 1))
        for i in range(n_frames)
    ]

    canvas = Image.new("RGB", (cols * tile_w, rows * tile_h), (15, 15, 15))
    for idx, ts in enumerate(timestamps):
        tile = Image.new("RGB", (tile_w, tile_h), (20, 20, 20))
        draw = ImageDraw.Draw(tile)
        draw.rectangle([(0, 0), (tile_w, banner_h)], fill=(0, 0, 0))
        lbl = f"#{idx+1:02d} {format_mm_ss(ts)}"
        draw.text((6, 3), lbl, fill=(255, 230, 0), font=font)

        raw = extract_frame_jpeg(video_path, ts)
        if raw:
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    avail_h = tile_h - banner_h
                    im.thumbnail((tile_w, avail_h), Image.Resampling.LANCZOS)
                    tile.paste(im, ((tile_w - im.width) // 2, banner_h + (avail_h - im.height) // 2))
            except Exception as e:
                draw.text((8, banner_h + 20), f"ERR: {e}"[:26], fill=(255, 80, 80), font=font)
        else:
            draw.text((8, banner_h + 20), "NO FRAME", fill=(255, 80, 80), font=font)

        draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(60, 60, 60), width=1)
        r, c = divmod(idx, cols)
        canvas.paste(tile, (c * tile_w, r * tile_h))

    canvas.save(out_jpg, quality=88)
    return n_frames


def main():
    parser = argparse.ArgumentParser(description="Build video filmstrips + audio RMS peaks for highlight selection.")
    parser.add_argument("--dest", required=True, help="Google Drive destination folder")
    parser.add_argument("--workdir", required=True, help="Working directory for video_highlights/")
    parser.add_argument("--years", nargs="*", default=None, help="Optional subset of year folders (e.g. 2024 2026)")
    args = parser.parse_args()

    dest = Path(args.dest).expanduser()
    workdir = Path(args.workdir).expanduser().resolve()
    vh_dir = workdir / "video_highlights"
    strips_dir = vh_dir / "filmstrips"
    vh_dir.mkdir(parents=True, exist_ok=True)
    strips_dir.mkdir(parents=True, exist_ok=True)

    short_path = vh_dir / "short_auto.json"
    map_path = vh_dir / "filmstrip_map.json"
    short_auto = json.loads(short_path.read_text(encoding="utf-8")) if short_path.exists() else {}

    roots = [dest / str(y) for y in args.years if (dest / str(y)).is_dir()] if args.years else [dest]
    cand_videos = []
    skipped_live = 0
    skipped_tagged = 0
    skipped_stub = 0

    for root in roots:
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.name.startswith("."):
                continue
            if p.suffix.lower() not in VIDEO_EXTS:
                continue
            if HIGHLIGHT_RE.search(p.stem):
                skipped_tagged += 1
                continue
            if has_sibling_image(p):
                skipped_live += 1
                continue
            try:
                st = p.stat()
                if st.st_size < 10240 or st.st_blocks <= 0:
                    skipped_stub += 1
                    continue
            except OSError:
                continue
            cand_videos.append(p)

    print(
        f"True un-tagged videos found: {len(cand_videos)} "
        f"(skipped: live_photo={skipped_live}, already_tagged={skipped_tagged}, cloud_stub={skipped_stub})",
        flush=True,
    )

    font = load_font(16)
    filmstrip_map = {}
    errors = []

    for idx, vp in enumerate(cand_videos, 1):
        rel = str(vp.relative_to(dest))
        vid_id = "vid_" + hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]
        try:
            dur = probe_duration(vp)
        except Exception as e:
            errors.append({"path": rel, "error": str(e)})
            continue

        if dur <= 7.5:
            short_auto[vid_id] = {
                "vid_id": vid_id,
                "source_path": str(vp),
                "rel_path": rel,
                "duration_sec": round(dur, 2),
                "start_sec": 0,
                "end_sec": max(1, int(round(dur))),
                "reason": "短片全段精華",
            }
        else:
            out_jpg = strips_dir / f"{vid_id}.jpg"
            n_frames = build_filmstrip(vp, dur, out_jpg, font) if not out_jpg.exists() else (16 if dur <= 45.0 else 25)
            peaks = extract_audio_peaks(vp)
            filmstrip_map[vid_id] = {
                "vid_id": vid_id,
                "source_path": str(vp),
                "rel_path": rel,
                "filename": vp.name,
                "duration_sec": round(dur, 2),
                "duration_mmss": format_mm_ss(dur),
                "grid": "4x4" if n_frames == 16 else "5x5",
                "audio_peaks": peaks,
                "filmstrip_path": str(out_jpg),
            }

        if idx % 20 == 0:
            print(f"  processed {idx}/{len(cand_videos)} videos...", flush=True)

    short_path.write_text(json.dumps(short_auto, ensure_ascii=False, indent=2), encoding="utf-8")
    map_path.write_text(json.dumps(filmstrip_map, ensure_ascii=False, indent=2), encoding="utf-8")
    if errors:
        (vh_dir / "probe_errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"Filmstrip prep complete: short_auto={len(short_auto)}, filmstrips_to_review={len(filmstrip_map)}, errors={len(errors)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
