#!/usr/bin/env python3
"""
Step 6 / Verify (Portable): Read-only Google Drive upload & FileProvider verification.
Accurately matches the single DriveFS metadata_sqlite_db for --dest without hardcoded account IDs.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import sqlite3
import subprocess
from pathlib import Path


def select_drivefs_db(dest: Path) -> sqlite3.Connection | None:
    root = Path.home() / "Library" / "Application Support" / "Google" / "DriveFS"
    if not root.is_dir():
        return None
    m_email = re.search(r"GoogleDrive-([^/]+)", str(dest))
    email_bytes = m_email.group(1).lower().encode("utf-8") if m_email else None

    candidates = []
    for db in sorted(root.glob("*/metadata_sqlite_db")):
        try:
            con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)
            con.execute("PRAGMA query_only=ON")
            score = 0
            if email_bytes:
                row = con.execute("SELECT value FROM properties WHERE property='driveway_account'").fetchone()
                if row and row[0] and email_bytes in row[0].lower():
                    score += 10
            folder_hit = con.execute(
                "SELECT 1 FROM items WHERE local_title=? AND is_folder=1 AND trashed=0 LIMIT 1",
                (dest.name,),
            ).fetchone()
            if folder_hit:
                score += 5
            candidates.append((score, con, db))
        except Exception:
            pass

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_score, best_con, best_db = candidates[0]
    for _, con, _ in candidates[1:]:
        con.close()
    print(f"Using DriveFS DB: {best_db.parent.name} (match score={best_score})", flush=True)
    return best_con


def eval_fileprovider(p: Path) -> tuple[Path, str]:
    res = subprocess.run(["fileproviderctl", "evaluate", str(p)], capture_output=True, timeout=20)
    return p, res.stdout.decode("utf-8", errors="replace")


def verify(dest: Path, out_json: Path, target_years: list[str] | None = None):
    if not dest.is_dir():
        raise RuntimeError(f"Drive destination folder missing: {dest}")

    con = select_drivefs_db(dest)
    files = []
    if target_years:
        for yr in target_years:
            yp = dest / str(yr)
            if yp.is_dir():
                files.extend(sorted(p for p in yp.rglob("*") if p.is_file() and not p.name.startswith(".")))
    else:
        files = sorted(p for p in dest.rglob("*") if p.is_file() and not p.name.startswith("."))

    uploaded = uploading = pending = 0
    mismatches = []
    total_logical_bytes = total_disk_bytes = 0
    records = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        eval_results = list(pool.map(eval_fileprovider, files))

    for idx, (p, text) in enumerate(eval_results, 1):
        st = p.stat()
        total_logical_bytes += st.st_size
        total_disk_bytes += st.st_blocks * 512

        is_up = re.search(r"^\s+isUploaded = 1;", text, re.M) is not None
        is_ing = re.search(r"^\s+isUploading = 1;", text, re.M) is not None
        ident_m = re.search(r"^\s+itemIdentifier = (\d+);", text, re.M)

        rel = str(p.relative_to(dest))
        if is_ing:
            uploading += 1
            records.append({"path": rel, "status": "uploading", "size": st.st_size})
        elif not is_up or not ident_m:
            pending += 1
            records.append({"path": rel, "status": "pending", "size": st.st_size})
        else:
            stable_id = int(ident_m.group(1))
            row = (
                con.execute(
                    "SELECT id, file_size, trashed, is_tombstone FROM items WHERE stable_id=?",
                    (stable_id,),
                ).fetchone()
                if con
                else ("unverified_no_db", st.st_size, 0, 0)
            )
            if not row:
                pending += 1
                records.append({"path": rel, "status": "pending_metadata", "size": st.st_size})
            else:
                fid, db_size, trashed, tomb = row
                if db_size != st.st_size or trashed or tomb:
                    mismatches.append({
                        "path": rel,
                        "local_size": st.st_size,
                        "db_size": db_size,
                        "trashed": trashed,
                        "tombstone": tomb,
                    })
                    records.append({"path": rel, "status": "mismatch", "id": fid, "size": st.st_size})
                else:
                    uploaded += 1
                    records.append({
                        "path": rel, "status": "uploaded", "id": fid,
                        "stable_id": stable_id, "size": st.st_size,
                    })

    if con:
        con.close()

    summary = {
        "dest": str(dest),
        "total_files": len(files),
        "uploaded": uploaded,
        "uploading": uploading,
        "pending": pending,
        "mismatches": len(mismatches),
        "mismatch_details": mismatches[:50],
        "total_logical_gb": round(total_logical_bytes / (1024 ** 3), 3),
        "total_on_disk_gb": round(total_disk_bytes / (1024 ** 3), 3),
        "records": records,
    }
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Drive verification complete: {uploaded}/{len(files)} uploaded | uploading={uploading} | "
        f"pending={pending} | mismatches={len(mismatches)} | logical={summary['total_logical_gb']} GB | on_disk={summary['total_on_disk_gb']} GB",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Verify Google Drive FileProvider upload status.")
    parser.add_argument("--dest", required=True, help="Google Drive backup folder path")
    parser.add_argument("--out", default="drive_verification.json", help="Output verification JSON path")
    parser.add_argument("--years", nargs="*", default=None, help="Optional subset of years to verify")
    args = parser.parse_args()
    verify(Path(args.dest).expanduser(), Path(args.out).expanduser(), args.years)


if __name__ == "__main__":
    main()
