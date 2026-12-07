#!/usr/bin/env python3
"""
Step 5/6 Helper (Portable): Evict local Google Drive FileProvider cache ONLY for files
verified uploaded in drive_verification.json using Apple's documented
FileManager.default.evictUbiquitousItem(at: URL) API.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import shutil
import subprocess
from pathlib import Path

VIDEO_EXTS = {".mov", ".mp4", ".m4v"}
IMAGE_EXTS = {".heic", ".jpg", ".jpeg", ".png", ".webp", ".dng", ".raw", ".gif", ".tif", ".tiff"}
HIGHLIGHT_RE = re.compile(r"_精華秒數_\d{4}-\d{4}_")

SWIFT_SRC = r"""
import Foundation

var ok = 0
var fail = 0
while let line = readLine() {
    let path = line.trimmingCharacters(in: .newlines)
    if path.isEmpty { continue }
    let url = URL(fileURLWithPath: path)
    do {
        try FileManager.default.evictUbiquitousItem(at: url)
        ok += 1
    } catch {
        fail += 1
        fputs("ERR\t\(path)\t\(error.localizedDescription)\n", stderr)
    }
}
print("EVICT_SUMMARY ok=\(ok) fail=\(fail)")
"""


def has_sibling_image(video_path: Path) -> bool:
    stem_l = video_path.stem.lower()
    for p in video_path.parent.iterdir():
        if p == video_path or p.name.startswith(".") or not p.is_file():
            continue
        if p.stem.lower() == stem_l and p.suffix.lower() in IMAGE_EXTS:
            return True
    return False


def ensure_helper_binary() -> Path:
    bin_path = Path("/tmp/evict_ubiquitous_helper")
    src_path = Path("/tmp/evict_ubiquitous_helper.swift")
    if not bin_path.exists():
        src_path.write_text(SWIFT_SRC, encoding="utf-8")
        res = subprocess.run(
            ["swiftc", "-O", str(src_path), "-o", str(bin_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Failed to compile Swift eviction helper: {res.stderr}")
    return bin_path


def evict_chunk(helper: Path, chunk: list[tuple[Path, int]]) -> tuple[int, int, list[str]]:
    payload = "\n".join(str(p) for p, _ in chunk) + "\n"
    res = subprocess.run([str(helper)], input=payload, capture_output=True, text=True, timeout=300)
    m = re.search(r"EVICT_SUMMARY ok=(\d+) fail=(\d+)", res.stdout)
    ok_cnt = int(m.group(1)) if m else 0
    fail_cnt = int(m.group(2)) if m else len(chunk)
    errs = [ln for ln in res.stderr.strip().splitlines() if ln] if res.stderr.strip() else []
    return ok_cnt, fail_cnt, errs


def main():
    parser = argparse.ArgumentParser(description="Safely evict verified Google Drive FileProvider local cache.")
    parser.add_argument("--verification", required=True, help="Path to drive_verification.json")
    parser.add_argument("--dest", default=None, help="Optional override for Google Drive root folder")
    parser.add_argument(
        "--require-video-highlighted",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Require _精華秒數_mmss-mmss_ on true videos before evicting (default: True)",
    )
    parser.add_argument("--workers", type=int, default=8, help="Concurrent eviction worker processes")
    parser.add_argument("--dry-run", action="store_true", help="Report eligible cache bytes without evicting")
    args = parser.parse_args()

    dv = json.loads(Path(args.verification).expanduser().read_text(encoding="utf-8"))
    dest = Path(args.dest or dv["dest"]).expanduser()
    if not dest.is_dir():
        raise SystemExit(f"Drive destination folder not found: {dest}")

    eligible = []
    skipped_not_uploaded = 0
    skipped_already_evicted = 0
    skipped_unhighlighted_video = 0
    skipped_missing = 0
    eligible_bytes = 0

    for rec in dv.get("records", []):
        if rec.get("status") != "uploaded" or (rec.get("size") or 0) <= 0:
            skipped_not_uploaded += 1
            continue
        p = dest / rec["path"]
        if not p.exists():
            skipped_missing += 1
            continue
        try:
            st = p.stat()
        except OSError:
            skipped_missing += 1
            continue
        if st.st_blocks == 0:
            skipped_already_evicted += 1
            continue

        if args.require_video_highlighted and p.suffix.lower() in VIDEO_EXTS and st.st_size >= 10240:
            if not HIGHLIGHT_RE.search(p.stem) and not has_sibling_image(p):
                skipped_unhighlighted_video += 1
                continue

        alloc = st.st_blocks * 512
        eligible.append((p, alloc))
        eligible_bytes += alloc

    # Largest files first so heavy videos clear disk immediately
    eligible.sort(key=lambda x: x[1], reverse=True)

    free_before_gb = shutil.disk_usage("/").free / (1024 ** 3)
    print(
        f"Eviction scan: eligible={len(eligible)} files (~{eligible_bytes / (1024**3):.2f} GiB on disk) | "
        f"already_evicted={skipped_already_evicted}, not_uploaded={skipped_not_uploaded}, "
        f"unhighlighted_videos={skipped_unhighlighted_video}, missing={skipped_missing} | free_before={free_before_gb:.2f} GiB",
        flush=True,
    )

    if args.dry_run or not eligible:
        return

    helper = ensure_helper_binary()
    chunk_size = 150
    chunks = [eligible[i : i + chunk_size] for i in range(0, len(eligible), chunk_size)]
    total_ok = 0
    total_fail = 0
    sample_errs = []

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(evict_chunk, helper, ch) for ch in chunks]
        for idx, fut in enumerate(as_completed(futs), 1):
            ok_c, fail_c, errs = fut.result()
            total_ok += ok_c
            total_fail += fail_c
            if errs and len(sample_errs) < 5:
                sample_errs.extend(errs[: 5 - len(sample_errs)])
            if idx % 5 == 0 or idx == len(chunks):
                print(f"  eviction chunks {idx}/{len(chunks)}: ok={total_ok}, fail={total_fail}", flush=True)

    if sample_errs:
        print("Eviction error sample:", "\n".join(sample_errs), flush=True)

    reclaimed_bytes = 0
    for p, prev_alloc in eligible:
        try:
            if p.stat().st_blocks == 0:
                reclaimed_bytes += prev_alloc
        except OSError:
            pass

    free_after_gb = shutil.disk_usage("/").free / (1024 ** 3)
    print(
        f"Eviction complete: evicted={total_ok}, failed={total_fail} | "
        f"released_blocks={reclaimed_bytes / (1024**3):.2f} GiB | free_after={free_after_gb:.2f} GiB",
        flush=True,
    )


if __name__ == "__main__":
    main()
