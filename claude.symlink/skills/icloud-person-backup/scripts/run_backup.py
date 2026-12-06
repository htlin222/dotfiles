#!/usr/bin/env python3
"""
Step 5 (Portable): Resumable, disk-guarded iCloud Photos -> Google Drive exporter.
Runs photo batches across all years first, then video chunks, enforcing disk guardrails.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path


def get_important_usage_free_gb(path: str = "/") -> float:
    """Query macOS APFS important-usage available space (includes reclaimable Optimize Storage)."""
    raw_gb = shutil.disk_usage(path).free / (1024 ** 3)
    swift_code = (
        "import Foundation\n"
        "let u = URL(fileURLWithPath: CommandLine.arguments[1])\n"
        "let v = try u.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])\n"
        "print(Double(v.volumeAvailableCapacityForImportantUsage ?? 0) / 1073741824.0)"
    )
    try:
        res = subprocess.run(["swift", "-e", swift_code, path], capture_output=True, text=True, timeout=15)
        if res.returncode == 0 and res.stdout.strip():
            val = float(res.stdout.strip().splitlines()[-1])
            if val > 0:
                return val
    except Exception:
        pass
    return raw_gb


def dir_size_gb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_blocks * 512
            except OSError:
                pass
    return total / (1024 ** 3)


def get_exported_uuids(export_db: Path) -> set[str]:
    if not export_db.exists():
        return set()
    con = sqlite3.connect(f"file:{export_db}?mode=ro", uri=True, timeout=10)
    try:
        rows = con.execute("SELECT DISTINCT uuid FROM export_data WHERE dest_size > 0").fetchall()
        return {r[0] for r in rows}
    except Exception:
        return set()
    finally:
        con.close()


def load_status(status_file: Path) -> dict:
    if status_file.exists():
        try:
            data = json.loads(status_file.read_text(encoding="utf-8"))
            if "batches" in data:
                return data
        except Exception:
            pass
    return {"batches": {}, "started_at": time.strftime("%Y-%m-%d %H:%M:%S")}


def save_status(status_file: Path, status: dict):
    tmp = status_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(status_file)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def discover_ordered_batches(uuid_dir: Path) -> list[Path]:
    files = list(uuid_dir.glob("*.txt"))

    def sort_key(p: Path):
        stem = p.stem
        m = re.match(r"^(\d{4})_(all|photos|videos(?:_p(\d+)|_h(\d+))?)$", stem)
        if m:
            yr = int(m.group(1))
            kind_str = m.group(2)
            part = int(m.group(3) or m.group(4) or 0)
            is_video = 1 if kind_str.startswith("videos") else 0
            return (is_video, -yr, part, stem)
        is_video = 1 if "video" in stem else 0
        return (is_video, 0, 0, stem)

    return sorted(files, key=sort_key)


def run_batch(
    batch_name: str,
    uuid_file: Path,
    cfg: dict,
    items_meta: dict,
    status: dict,
    status_file: Path,
    template_py: Path,
    event_names_json: Path,
    export_db: Path,
    report_dir: Path,
) -> int:
    uuids = [line.strip() for line in uuid_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not uuids:
        return 0

    b_hash = file_sha256(uuid_file)
    prev = status["batches"].get(batch_name)
    if prev and prev.get("status") == "success" and prev.get("uuid_sha256") == b_hash:
        print(f"[SKIP] Batch {batch_name} already completed ({prev.get('total_in_batch')} items).", flush=True)
        return 0

    lib_path = Path(cfg["library"]).expanduser().resolve()
    dest_path = Path(cfg["dest"]).expanduser()
    dest_path.mkdir(parents=True, exist_ok=True)
    photos_originals = lib_path / "originals"

    already_exported = get_exported_uuids(export_db)
    rem_uuids = [u for u in uuids if u not in already_exported]
    batch_gb = sum((items_meta.get(u, {}).get("size_bytes") or 0) for u in rem_uuids) / (1024 ** 3)

    free_gb = shutil.disk_usage("/").free / (1024 ** 3)
    effective_gb = get_important_usage_free_gb("/")
    orig_gb = dir_size_gb(photos_originals)
    req_effective_gb = max(25.0, batch_gb * 2.1 + 15.0)
    req_raw_gb = max(10.0, batch_gb * 1.2 + 8.0)

    print(
        f"\n[CHECK] Batch {batch_name}: total={len(uuids)}, not_in_exportdb={len(rem_uuids)} (~{batch_gb:.2f} GB) | "
        f"free_raw={free_gb:.2f} GiB (effective={effective_gb:.2f} GiB) | "
        f"required raw>={req_raw_gb:.2f} & effective>={req_effective_gb:.2f} GiB | originals={orig_gb:.2f} GiB",
        flush=True,
    )

    if effective_gb < req_effective_gb or free_gb < req_raw_gb:
        drive_gb = dir_size_gb(dest_path)
        completed = [k for k, v in status["batches"].items() if v.get("status") == "success"]
        all_batches = [p.stem for p in discover_ordered_batches(uuid_file.parent)]
        remaining = [b for b in all_batches if b not in completed]
        print(
            f"\n[DISK GUARDRAIL TRIGGERED - EXIT 42]\n"
            f"  Next batch '{batch_name}' needs ~{batch_gb:.2f} GB "
            f"(required raw>={req_raw_gb:.2f} & effective>={req_effective_gb:.2f} GiB), "
            f"but free_raw={free_gb:.2f} GiB, effective={effective_gb:.2f} GiB.\n"
            f"  Photos originals/ allocated size: {orig_gb:.2f} GiB\n"
            f"  Google Drive folder allocated size: {drive_gb:.2f} GiB\n"
            f"  Completed batches: {completed}\n"
            f"  Remaining batches: {remaining}",
            flush=True,
        )
        return 42

    report_file = report_dir / f"report_{batch_name}.json"
    env = os.environ.copy()
    env["EVENT_NAMES_JSON"] = str(event_names_json)

    cmd = [
        "uvx",
        "osxphotos",
        "export",
        str(dest_path),
        "--library",
        str(lib_path),
        "--exportdb",
        str(export_db),
        "--uuid-from-file",
        str(uuid_file),
        "--directory",
        "{created.year}/{created.mm}/{created.dd}",
        "--filename",
        f"{{function:{template_py}::resolve_name}}",
        "--download-missing",
        "--update",
        "--retry",
        "3",
        "--report",
        str(report_file),
    ]

    print(f"[RUN] Exporting {batch_name} ({len(uuids)} items)...", flush=True)
    t0 = time.time()
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    elapsed = time.time() - t0
    free_after = shutil.disk_usage("/").free / (1024 ** 3)

    if proc.returncode != 0:
        print(f"[ERROR] Batch {batch_name} failed (rc={proc.returncode}):\n{proc.stderr[-1500:]}", flush=True)
        status["batches"][batch_name] = {
            "status": "error",
            "returncode": proc.returncode,
            "stderr_tail": proc.stderr[-1000:],
            "elapsed_sec": round(elapsed, 1),
            "free_gb_after": round(free_after, 2),
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        save_status(status_file, status)
        return 1

    exported = skipped = missing = errors = 0
    if report_file.exists():
        rep = json.loads(report_file.read_text(encoding="utf-8"))
        for r in rep:
            if r.get("error"):
                errors += 1
            if r.get("missing"):
                missing += 1
            if r.get("exported"):
                exported += 1
            elif r.get("skipped"):
                skipped += 1

    status["batches"][batch_name] = {
        "status": "success",
        "uuid_sha256": b_hash,
        "total_in_batch": len(uuids),
        "exported": exported,
        "skipped": skipped,
        "missing": missing,
        "errors": errors,
        "elapsed_sec": round(elapsed, 1),
        "free_gb_after": round(free_after, 2),
        "completed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_status(status_file, status)
    print(
        f"[DONE] {batch_name}: exported={exported}, skipped={skipped}, missing={missing}, errors={errors} "
        f"in {elapsed:.1f}s | free_disk={free_after:.2f} GiB",
        flush=True,
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description="Run resumable iCloud Photos export to Google Drive.")
    parser.add_argument("--config", required=True, help="Path to target_config.json")
    parser.add_argument("--batch", default=None, help="Optional single batch name to run (e.g. 2026_all)")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    workdir = Path(cfg["workdir"]).expanduser().resolve()
    uuid_dir = workdir / "uuids_v2"
    report_dir = workdir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    export_db = workdir / "osxphotos_export.db"
    audit_file = workdir / "image_look" / "final_audit.json"
    event_names_json = workdir / "image_look" / "event_names.json"
    status_file = workdir / "backup_status.json"
    template_py = Path(__file__).resolve().parent / "filename_template.py"

    if not event_names_json.exists():
        raise SystemExit(f"event_names.json missing: {event_names_json}")

    audit = json.loads(audit_file.read_text(encoding="utf-8"))
    items_meta = audit.get("items", {})
    status = load_status(status_file)

    if args.batch:
        batch_files = [uuid_dir / f"{args.batch}.txt"]
    else:
        batch_files = discover_ordered_batches(uuid_dir)

    for bf in batch_files:
        if not bf.exists():
            raise SystemExit(f"Batch file not found: {bf}")
        rc = run_batch(
            bf.stem,
            bf,
            cfg,
            items_meta,
            status,
            status_file,
            template_py,
            event_names_json,
            export_db,
            report_dir,
        )
        if rc != 0:
            sys.exit(rc)

    print("\nAll batches finished cleanly!", flush=True)


if __name__ == "__main__":
    main()
