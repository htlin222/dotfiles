#!/usr/bin/env python3
"""
Step 1 (Portable): Discover target person clusters, albums, Google Drive mounts,
and render discovery contact sheets for visual confirmation.
"""

import argparse
import glob
import json
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

APPLE_EPOCH = 978307200


def load_font(size: int):
    for fp in [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/Library/Fonts/Arial.ttf",
    ]:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def find_thumb(deriv_root: Path, uuid: str) -> str | None:
    cands = [
        deriv_root / "masters" / uuid[0] / f"{uuid}_4_5005_c.jpeg",
        deriv_root / uuid[0] / f"{uuid}_1_105_c.jpeg",
        deriv_root / uuid[0] / f"{uuid}_1_102_o.jpeg",
    ]
    for p in cands:
        if p.exists():
            return str(p)
    hits = glob.glob(str(deriv_root / "**" / f"{uuid}*.jpeg"), recursive=True)
    if hits:
        return hits[0]
    hits_jpg = glob.glob(str(deriv_root / "**" / f"{uuid}*.jpg"), recursive=True)
    return hits_jpg[0] if hits_jpg else None


def render_tile(img_path: str | None, label: str, font, tile_w=300, tile_h=300, banner_h=28) -> Image.Image:
    tile = Image.new("RGB", (tile_w, tile_h), (20, 20, 20))
    draw = ImageDraw.Draw(tile)
    draw.rectangle([(0, 0), (tile_w, banner_h)], fill=(0, 0, 0))
    draw.text((4, 4), label[:34], fill=(255, 230, 0), font=font)
    if img_path and os.path.exists(img_path):
        try:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                avail_h = tile_h - banner_h
                im.thumbnail((tile_w, avail_h), Image.Resampling.LANCZOS)
                tile.paste(im, ((tile_w - im.width) // 2, banner_h + (avail_h - im.height) // 2))
        except Exception as e:
            draw.text((8, banner_h + 20), f"ERR: {e}"[:28], fill=(255, 80, 80), font=font)
    else:
        draw.text((8, banner_h + 20), "NO THUMB", fill=(255, 80, 80), font=font)
    draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(60, 60, 60), width=1)
    return tile


def detect_google_drives():
    cloud_root = Path.home() / "Library" / "CloudStorage"
    drives = []
    if cloud_root.is_dir():
        for gd in sorted(cloud_root.glob("GoogleDrive-*")):
            for sub in ["我的雲端硬碟", "My Drive"]:
                cand = gd / sub
                if cand.is_dir():
                    drives.append(str(cand))
    drivefs_root = Path.home() / "Library" / "Application Support" / "Google" / "DriveFS"
    dbs = sorted(str(p) for p in drivefs_root.glob("*/metadata_sqlite_db")) if drivefs_root.is_dir() else []
    return drives, dbs


def render_cluster_sheet(clusters: list[dict], out_path: Path, cols: int = 5):
    if not clusters:
        return
    rows = (len(clusters) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * 300, rows * 300), (15, 15, 15))
    font = load_font(15)
    for idx, cl in enumerate(clusters):
        lbl = f"PID {cl['pid']} ({cl['cnt']}) {cl['min_yr']}..{cl['max_yr']}"
        tile = render_tile(cl.get("thumb"), lbl, font)
        r, c = divmod(idx, cols)
        canvas.paste(tile, (c * 300, r * 300))
    canvas.save(out_path, quality=90)


def main():
    parser = argparse.ArgumentParser(description="Discover person clusters and Google Drive mounts in Photos library.")
    parser.add_argument("--person", required=True, help="Target person display/nick name (e.g. 姆姆)")
    parser.add_argument("--aliases", default="", help="Comma-separated aliases (e.g. 林曦,母母)")
    parser.add_argument("--start-date", default=None, help="Optional birth/start date YYYY-MM-DD")
    parser.add_argument(
        "--library",
        default=str(Path.home() / "Pictures" / "Photos Library.photoslibrary"),
        help="Path to Photos Library.photoslibrary",
    )
    parser.add_argument("--workdir", required=True, help="Working directory for discovery/audit outputs")
    parser.add_argument("--write-config", action="store_true", help="Write target_config.json using provided IDs")
    parser.add_argument("--person-ids", default="", help="Comma-separated ZPERSON Z_PKs for target person")
    parser.add_argument("--family-ids", default="", help="Comma-separated ZPERSON Z_PKs for family reference")
    parser.add_argument("--explicit-albums", default="", help="Comma-separated ZGENERICALBUM Z_PKs")
    parser.add_argument("--dest", default="", help="Destination Google Drive backup folder")
    args = parser.parse_args()

    lib_path = Path(args.library).expanduser().resolve()
    workdir = Path(args.workdir).expanduser().resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    disc_dir = workdir / "discovery"
    disc_dir.mkdir(parents=True, exist_ok=True)

    aliases = [a.strip() for a in args.aliases.split(",") if a.strip()]
    search_terms = [args.person.strip()] + [a for a in aliases if a != args.person.strip()]

    if args.write_config:
        pids = [int(x) for x in args.person_ids.split(",") if x.strip()]
        fids = [int(x) for x in args.family_ids.split(",") if x.strip()]
        albs = [int(x) for x in args.explicit_albums.split(",") if x.strip()]
        if not pids:
            raise SystemExit("--write-config requires --person-ids")
        if not args.dest:
            raise SystemExit("--write-config requires --dest")
        dest_path = Path(args.dest).expanduser()
        dest_path.mkdir(parents=True, exist_ok=True)
        cfg = {
            "person_name": args.person.strip(),
            "aliases": aliases,
            "start_date": args.start_date,
            "library": str(lib_path),
            "workdir": str(workdir),
            "person_ids": pids,
            "family_ids": fids,
            "explicit_albums": albs,
            "dest": str(dest_path),
        }
        cfg_path = workdir / "target_config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote config: {cfg_path}")
        return

    db_path = lib_path / "database" / "Photos.sqlite"
    deriv_root = lib_path / "resources" / "derivatives"
    if not db_path.exists():
        raise SystemExit(f"Photos database not found: {db_path}")

    drives, dbs = detect_google_drives()
    print("=== Detected Google Drive Mounts ===")
    for d in drives:
        print("  Mount:", d)
    if not drives:
        print("  (none detected under ~/Library/CloudStorage/GoogleDrive-*)")
    print("=== Detected DriveFS Metadata DBs ===")
    for d in dbs:
        print("  DB:", d)

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    c = con.cursor()

    # 1. Matching named ZPERSON records
    named_matches = []
    for term in search_terms:
        c.execute(
            "SELECT Z_PK, ZDISPLAYNAME, ZFULLNAME, ZAGETYPE, ZGENDERTYPE FROM ZPERSON "
            "WHERE ZDISPLAYNAME LIKE ? OR ZFULLNAME LIKE ?",
            (f"%{term}%", f"%{term}%"),
        )
        for r in c.fetchall():
            if r not in named_matches:
                named_matches.append(r)
    print("\n=== Named ZPERSON Matches ===")
    for r in named_matches:
        print(f"  PID {r[0]}: display={r[1]!r}, full={r[2]!r}, age={r[3]}, gen={r[4]}")

    # 2. Matching Albums
    album_matches = []
    for term in search_terms:
        c.execute(
            "SELECT Z_PK, ZTITLE FROM ZGENERICALBUM WHERE ZTRASHEDSTATE = 0 AND ZTITLE LIKE ?",
            (f"%{term}%",),
        )
        for r in c.fetchall():
            if r not in album_matches:
                album_matches.append(r)
    print("\n=== Matching Albums ===")
    for aid, title in album_matches:
        c.execute("SELECT count(DISTINCT Z_3ASSETS) FROM Z_33ASSETS WHERE Z_33ALBUMS = ?", (aid,))
        cnt = c.fetchone()[0]
        c.execute(
            """
            SELECT df.ZPERSONFORFACE, count(DISTINCT df.ZASSETFORFACE) as hits
            FROM Z_33ASSETS ja
            JOIN ZDETECTEDFACE df ON df.ZASSETFORFACE = ja.Z_3ASSETS
            WHERE ja.Z_33ALBUMS = ? AND df.ZPERSONFORFACE IS NOT NULL
            GROUP BY df.ZPERSONFORFACE ORDER BY hits DESC LIMIT 5
            """,
            (aid,),
        )
        top_faces = c.fetchall()
        print(f"  Album {aid} {title!r} ({cnt} assets) -> top faces: {top_faces}")

    # 3. Top 20 ZPERSON clusters across BOTH ZPERSONFORFACE and ZPERSONFORTEMPORALDETECTEDFACES
    c.execute("""
        SELECT t.pid, count(DISTINCT t.asset_pk) as total_assets,
               min(a.ZDATECREATED), max(a.ZDATECREATED),
               sum(CASE WHEN a.ZKIND = 0 THEN 1 ELSE 0 END) as photos_approx,
               p.ZDISPLAYNAME, p.ZFULLNAME, p.ZAGETYPE, p.ZGENDERTYPE
        FROM (
            SELECT ZPERSONFORFACE as pid, ZASSETFORFACE as asset_pk
            FROM ZDETECTEDFACE WHERE ZPERSONFORFACE IS NOT NULL AND ZASSETFORFACE IS NOT NULL
            UNION
            SELECT ZPERSONFORTEMPORALDETECTEDFACES as pid, ZASSETFORTEMPORALDETECTEDFACES as asset_pk
            FROM ZDETECTEDFACE WHERE ZPERSONFORTEMPORALDETECTEDFACES IS NOT NULL AND ZASSETFORTEMPORALDETECTEDFACES IS NOT NULL
        ) t
        JOIN ZASSET a ON a.Z_PK = t.asset_pk AND a.ZTRASHEDSTATE = 0
        LEFT JOIN ZPERSON p ON p.Z_PK = t.pid
        GROUP BY t.pid
        ORDER BY total_assets DESC
        LIMIT 20
    """)
    top_clusters = []
    print("\n=== Top 20 Face+Temporal Clusters ===")
    for pid, cnt, mind, maxd, _, dname, fname, age, gen in c.fetchall():
        ms = datetime.fromtimestamp(mind + APPLE_EPOCH).strftime("%Y-%m-%d") if mind else "?"
        xs = datetime.fromtimestamp(maxd + APPLE_EPOCH).strftime("%Y-%m-%d") if maxd else "?"
        c.execute(
            "SELECT a.ZUUID FROM ZDETECTEDFACE df JOIN ZASSET a ON df.ZASSETFORFACE = a.Z_PK "
            "WHERE df.ZPERSONFORFACE = ? AND a.ZKIND = 0 AND a.ZTRASHEDSTATE = 0 ORDER BY df.ZSIZE DESC LIMIT 5",
            (pid,),
        )
        thumb = None
        for (u,) in c.fetchall():
            thumb = find_thumb(deriv_root, u)
            if thumb:
                break
        rec = {
            "pid": pid,
            "cnt": cnt,
            "min_date": ms,
            "max_date": xs,
            "min_yr": ms[:4],
            "max_yr": xs[:4],
            "name": fname or dname or "",
            "age": age,
            "gen": gen,
            "thumb": thumb,
        }
        top_clusters.append(rec)
        print(f"  PID {pid:5d}: {cnt:4d} assets | {ms}..{xs} | name={rec['name']!r} | age={age} gen={gen}")

    top_sheet = disc_dir / "top_clusters.jpg"
    render_cluster_sheet(top_clusters, top_sheet, cols=5)
    print(f"\nSaved top clusters contact sheet: {top_sheet}")

    # 4. Early/baby clusters if start_date given
    early_clusters = []
    if args.start_date:
        sd = datetime.strptime(args.start_date, "%Y-%m-%d")
        w_start = (sd - timedelta(days=7)).timestamp() - APPLE_EPOCH
        w_end = (sd + timedelta(days=548)).timestamp() - APPLE_EPOCH
        c.execute(
            """
            SELECT df.ZPERSONFORFACE, count(DISTINCT a.Z_PK) as cnt, min(a.ZDATECREATED), max(a.ZDATECREATED),
                   p.ZAGETYPE, p.ZGENDERTYPE
            FROM ZDETECTEDFACE df
            JOIN ZASSET a ON df.ZASSETFORFACE = a.Z_PK AND a.ZTRASHEDSTATE = 0
            LEFT JOIN ZPERSON p ON p.Z_PK = df.ZPERSONFORFACE
            WHERE df.ZPERSONFORFACE IS NOT NULL
            GROUP BY df.ZPERSONFORFACE
            HAVING min(a.ZDATECREATED) >= ? AND max(a.ZDATECREATED) <= ? AND cnt >= 5
            ORDER BY cnt DESC
            LIMIT 15
            """,
            (w_start, w_end),
        )
        print("\n=== Early/Baby-Era Unmerged Clusters ===")
        for pid, cnt, mind, maxd, age, gen in c.fetchall():
            ms = datetime.fromtimestamp(mind + APPLE_EPOCH).strftime("%Y-%m-%d")
            xs = datetime.fromtimestamp(maxd + APPLE_EPOCH).strftime("%Y-%m-%d")
            c.execute(
                "SELECT a.ZUUID FROM ZDETECTEDFACE df JOIN ZASSET a ON df.ZASSETFORFACE = a.Z_PK "
                "WHERE df.ZPERSONFORFACE = ? AND a.ZKIND = 0 AND a.ZTRASHEDSTATE = 0 LIMIT 3",
                (pid,),
            )
            thumb = None
            for (u,) in c.fetchall():
                thumb = find_thumb(deriv_root, u)
                if thumb:
                    break
            early_clusters.append({
                "pid": pid, "cnt": cnt, "min_date": ms, "max_date": xs,
                "min_yr": ms[:4], "max_yr": xs[:4], "age": age, "gen": gen, "thumb": thumb,
            })
            print(f"  PID {pid:5d}: {cnt:3d} assets | {ms}..{xs} | age={age} gen={gen}")
        if early_clusters:
            early_sheet = disc_dir / "early_clusters.jpg"
            render_cluster_sheet(early_clusters, early_sheet, cols=5)
            print(f"Saved early clusters contact sheet: {early_sheet}")

    summary = {
        "drives": drives,
        "drivefs_dbs": dbs,
        "named_matches": named_matches,
        "album_matches": album_matches,
        "top_clusters": top_clusters,
        "early_clusters": early_clusters,
    }
    (disc_dir / "discovery_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
