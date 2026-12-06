#!/usr/bin/env python3
"""
Step 2 (Portable): Build Core Plan A + Plan B 6-pool Candidate Set,
3x3 Reference Sheet, and Chronological 5x5 Pass 1 Contact Sheets.
"""

import argparse
import bisect
import glob
import json
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import osxphotos

APPLE_EPOCH = 978307200

PERSON_LABELS_LOWER = {
    "人", "嬰兒", "兒童", "幼兒", "小孩", "人群", "兒童遊戲場", "嬰兒車", "玩具", "遊樂場",
    "人像", "女孩", "男孩", "家庭",
    "person", "people", "baby", "child", "toddler", "infant", "kid", "girl", "boy",
    "family", "playground", "stroller", "toy", "crowd", "portrait",
}

GENERIC_APP_ALBUMS = {
    "Instagram", "WeChat", "Twitter", "𝕏", "Dropbox", "SynologyPhotos",
    "微博", "Lightroom", "DJI Works", "DJI Import", "Facebook", "Line", "WhatsApp",
}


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


def render_tile(img_path: str | None, tile_w: int, tile_h: int, banner_h: int, label: str, font) -> Image.Image:
    tile = Image.new("RGB", (tile_w, tile_h), (20, 20, 20))
    draw = ImageDraw.Draw(tile)
    draw.rectangle([(0, 0), (tile_w, banner_h)], fill=(0, 0, 0))
    draw.text((4, 3), label[:36], fill=(255, 230, 0), font=font)

    if img_path and os.path.exists(img_path):
        try:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                avail_h = tile_h - banner_h
                im.thumbnail((tile_w, avail_h), Image.Resampling.LANCZOS)
                tile.paste(im, ((tile_w - im.width) // 2, banner_h + (avail_h - im.height) // 2))
        except Exception as e:
            draw.text((10, banner_h + 20), f"ERR: {e}"[:28], fill=(255, 80, 80), font=font)
    else:
        draw.text((10, banner_h + 20), "NO THUMB", fill=(255, 80, 80), font=font)

    draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(60, 60, 60), width=1)
    return tile


def main():
    parser = argparse.ArgumentParser(description="Build Plan A core and Plan B candidate sheets.")
    parser.add_argument("--config", required=True, help="Path to target_config.json")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    person_name = cfg["person_name"]
    person_ids = [int(x) for x in cfg["person_ids"]]
    family_ids = [int(x) for x in cfg.get("family_ids", [])]
    explicit_albums = [int(x) for x in cfg.get("explicit_albums", [])]
    lib_path = Path(cfg["library"]).expanduser().resolve()
    workdir = Path(cfg["workdir"]).expanduser().resolve()

    db_path = lib_path / "database" / "Photos.sqlite"
    deriv_root = lib_path / "resources" / "derivatives"
    out_dir = workdir / "image_look"
    pass1_dir = out_dir / "pass1_sheets"
    out_dir.mkdir(parents=True, exist_ok=True)
    pass1_dir.mkdir(parents=True, exist_ok=True)
    for old in pass1_dir.glob("sheet_*.jpg"):
        old.unlink()

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    c = con.cursor()

    pid_placeholders = ",".join("?" for _ in person_ids)

    # 1. Core Plan A
    print("Building Core Plan A set...", flush=True)
    c.execute(
        f"SELECT DISTINCT ZASSETFORFACE, ZPERSONFORFACE FROM ZDETECTEDFACE "
        f"WHERE ZPERSONFORFACE IN ({pid_placeholders}) AND ZASSETFORFACE IS NOT NULL",
        person_ids,
    )
    face_map = c.fetchall()

    c.execute(
        f"SELECT DISTINCT ZASSETFORTEMPORALDETECTEDFACES, ZPERSONFORTEMPORALDETECTEDFACES FROM ZDETECTEDFACE "
        f"WHERE ZPERSONFORTEMPORALDETECTEDFACES IN ({pid_placeholders}) AND ZASSETFORTEMPORALDETECTEDFACES IS NOT NULL",
        person_ids,
    )
    temp_map = c.fetchall()

    alb_core = []
    if explicit_albums:
        ap = ",".join("?" for _ in explicit_albums)
        c.execute(f"SELECT DISTINCT Z_3ASSETS FROM Z_33ASSETS WHERE Z_33ALBUMS IN ({ap})", explicit_albums)
        alb_core = [r[0] for r in c.fetchall()]

    core_tags: dict[int, set[str]] = {}
    for pk, pid in face_map:
        core_tags.setdefault(pk, set()).add(f"core_face_{pid}")
    for pk, pid in temp_map:
        core_tags.setdefault(pk, set()).add(f"core_temporal_video_{pid}")
    for pk in alb_core:
        core_tags.setdefault(pk, set()).add("core_album")

    if not core_tags:
        raise SystemExit("No Core assets found for configured person_ids/explicit_albums!")

    # Determine effective start_date
    if cfg.get("start_date"):
        sd = datetime.strptime(cfg["start_date"], "%Y-%m-%d") - timedelta(days=7)
        start_apple = sd.timestamp() - APPLE_EPOCH
        early_end_apple = (sd + timedelta(days=67)).timestamp() - APPLE_EPOCH
    else:
        cp = ",".join(str(x) for x in core_tags.keys())
        c.execute(f"SELECT min(ZDATECREATED) FROM ZASSET WHERE ZTRASHEDSTATE = 0 AND Z_PK IN ({cp})")
        min_dt = c.fetchone()[0] or 0
        start_apple = min_dt - 7 * 86400
        early_end_apple = start_apple

    core_pk_sql = ",".join(str(x) for x in core_tags.keys())
    c.execute(
        f"""
        SELECT a.Z_PK, a.ZUUID, a.ZKIND, a.ZDATECREATED, a.ZISDETECTEDSCREENSHOT,
               aaa.ZORIGINALFILESIZE, aaa.ZORIGINALFILENAME
        FROM ZASSET a
        LEFT JOIN ZADDITIONALASSETATTRIBUTES aaa ON aaa.ZASSET = a.Z_PK
        WHERE a.ZTRASHEDSTATE = 0
          AND (a.ZDATECREATED >= ? OR a.Z_PK IN ({core_pk_sql}))
        """,
        (start_apple,),
    )

    all_assets = {}
    for pk, uuid, kind, dt, is_ss, sz, orig_fn in c.fetchall():
        d_obj = datetime.fromtimestamp(dt + APPLE_EPOCH) if dt is not None else None
        all_assets[pk] = {
            "pk": pk,
            "uuid": uuid,
            "kind": kind,
            "dt": dt,
            "date": d_obj.strftime("%Y-%m-%d %H:%M:%S") if d_obj else "unknown",
            "year": d_obj.year if d_obj else 0,
            "is_ss": bool(is_ss),
            "size_bytes": sz or 0,
            "orig_filename": orig_fn or uuid,
        }

    core_plan_a = []
    core_pks = set()
    core_times = []
    for pk, tags in core_tags.items():
        if pk not in all_assets:
            continue
        core_pks.add(pk)
        item = dict(all_assets[pk])
        item["sources"] = sorted(tags)
        core_plan_a.append(item)
        if item["dt"] is not None:
            core_times.append(item["dt"])

    core_plan_a.sort(key=lambda x: x["dt"] or 0)
    core_times.sort()
    (out_dir / "core_plan_a.json").write_text(json.dumps(core_plan_a, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Core Plan A: {len(core_plan_a)} items (P={sum(1 for x in core_plan_a if x['kind']==0)}, V={sum(1 for x in core_plan_a if x['kind']==1)})")

    # 2. Auto-discover high-overlap albums (>=3 core items, non-generic app albums)
    c.execute(f"""
        SELECT alb.Z_PK, alb.ZTITLE,
               count(DISTINCT CASE WHEN a.Z_PK IN ({core_pk_sql}) THEN a.Z_PK END) as in_core
        FROM ZGENERICALBUM alb
        JOIN Z_33ASSETS ja ON ja.Z_33ALBUMS = alb.Z_PK
        JOIN ZASSET a ON a.Z_PK = ja.Z_3ASSETS AND a.ZTRASHEDSTATE = 0
        WHERE alb.ZTITLE IS NOT NULL AND alb.ZTRASHEDSTATE = 0
          AND alb.ZTITLE NOT LIKE 'progress-%'
        GROUP BY alb.Z_PK, alb.ZTITLE
        HAVING in_core >= 3
    """)
    high_overlap_albums = [aid for aid, title, _ in c.fetchall() if title not in GENERIC_APP_ALBUMS]
    target_albums = sorted(set(high_overlap_albums) | set(explicit_albums))
    pool2_pks = set()
    if target_albums:
        tp = ",".join(str(x) for x in target_albums)
        c.execute(f"SELECT DISTINCT Z_3ASSETS FROM Z_33ASSETS WHERE Z_33ALBUMS IN ({tp})")
        pool2_pks = {r[0] for r in c.fetchall()}
    print(f"High-overlap albums discovered: {len(target_albums)} albums")

    c.execute("SELECT DISTINCT ZASSETFORFACE FROM ZDETECTEDFACE WHERE ZASSETFORFACE IS NOT NULL")
    has_face_pks = {r[0] for r in c.fetchall()}

    print("Loading osxphotos PhotosDB for scene labels...", flush=True)
    pdb = osxphotos.PhotosDB(dbfile=str(lib_path))

    candidates = []
    pool_counts = {f"pool{i}": 0 for i in range(1, 7)}
    missing_thumbs = []

    for pk, info in all_assets.items():
        if pk in core_pks:
            continue
        dt = info["dt"]
        if dt is None or dt < start_apple:
            continue
        is_ss = info["is_ss"]
        kind = info["kind"]

        pools = []
        if cfg.get("start_date") and not is_ss and dt < early_end_apple:
            pools.append("pool1_early")
            pool_counts["pool1"] += 1
        if pk in pool2_pks:
            pools.append("pool2_album")
            pool_counts["pool2"] += 1
        if kind == 1:
            pools.append("pool3_video")
            pool_counts["pool3"] += 1
        if not is_ss:
            idx = bisect.bisect_left(core_times, dt)
            if (idx < len(core_times) and abs(core_times[idx] - dt) <= 1800) or \
               (idx > 0 and abs(core_times[idx - 1] - dt) <= 1800):
                pools.append("pool4_time_30m")
                pool_counts["pool4"] += 1
        if kind == 0 and not is_ss and pk in has_face_pks:
            pools.append("pool5_any_face")
            pool_counts["pool5"] += 1
        if not pools and kind == 0 and not is_ss:
            p_obj = pdb.get_photo(info["uuid"])
            if p_obj and ({str(l).lower() for l in p_obj.labels} & PERSON_LABELS_LOWER):
                pools.append("pool6_scene_label")
                pool_counts["pool6"] += 1

        if not pools:
            continue

        thumb = find_thumb(deriv_root, info["uuid"])
        if not thumb:
            missing_thumbs.append({"uuid": info["uuid"], "pk": pk, "date": info["date"], "kind": kind})

        cand = dict(info)
        cand["pools"] = pools
        cand["thumb_path"] = thumb
        candidates.append(cand)

    candidates.sort(key=lambda x: x["dt"] or 0)
    (out_dir / "candidates.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "missing_thumbs.json").write_text(json.dumps(missing_thumbs, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Plan B Candidates: {len(candidates)} | pools={pool_counts} | missing_thumbs={len(missing_thumbs)}")

    # 3. Auto-build 3x3 Reference Sheet across Core years + optional family shot
    core_years = sorted({x["year"] for x in core_plan_a if x["year"] > 0})
    ref_tiles = []

    def pick_year_portrait(yr: int) -> str | None:
        ys = datetime(yr, 1, 1).timestamp() - APPLE_EPOCH
        ye = datetime(yr + 1, 1, 1).timestamp() - APPLE_EPOCH
        c.execute(
            f"""
            SELECT a.ZUUID, df.ZSIZE,
                   (SELECT count(*) FROM ZDETECTEDFACE df2 WHERE df2.ZASSETFORFACE = a.Z_PK) as n_faces
            FROM ZDETECTEDFACE df
            JOIN ZASSET a ON df.ZASSETFORFACE = a.Z_PK
            WHERE df.ZPERSONFORFACE IN ({pid_placeholders})
              AND a.ZKIND = 0 AND a.ZTRASHEDSTATE = 0
              AND a.ZDATECREATED >= ? AND a.ZDATECREATED < ?
            ORDER BY (n_faces = 1) DESC, df.ZSIZE DESC
            LIMIT 15
            """,
            person_ids + [ys, ye],
        )
        for u, _, _ in c.fetchall():
            t = find_thumb(deriv_root, u)
            if t:
                return t
        return None

    # Fill up to 8 year portraits (or 9 if no family_ids)
    max_yr_slots = 8 if family_ids else 9
    if len(core_years) > max_yr_slots:
        idxs = [round(i * (len(core_years) - 1) / (max_yr_slots - 1)) for i in range(max_yr_slots)]
        chosen_years = [core_years[i] for i in idxs]
    else:
        chosen_years = core_years

    for yr in chosen_years:
        tp = pick_year_portrait(yr)
        ref_tiles.append((f"{len(ref_tiles)+1}. {person_name} {yr}", tp))

    # If fewer than max_yr_slots, add earliest newborn/first-month shot if available
    if len(ref_tiles) < max_yr_slots:
        for item in core_plan_a:
            if item["kind"] == 0:
                tp = find_thumb(deriv_root, item["uuid"])
                if tp and tp not in [t[1] for t in ref_tiles]:
                    ref_tiles.append((f"{len(ref_tiles)+1}. {person_name} {item['date'][:7]}", tp))
                    if len(ref_tiles) >= max_yr_slots:
                        break

    if family_ids:
        fp_sql = ",".join("?" for _ in family_ids)
        c.execute(
            f"""
            SELECT a.ZUUID
            FROM ZASSET a
            WHERE a.ZKIND = 0 AND a.ZTRASHEDSTATE = 0
              AND a.Z_PK IN (SELECT ZASSETFORFACE FROM ZDETECTEDFACE WHERE ZPERSONFORFACE IN ({pid_placeholders}))
              AND a.Z_PK IN (SELECT ZASSETFORFACE FROM ZDETECTEDFACE WHERE ZPERSONFORFACE IN ({fp_sql}))
            ORDER BY a.ZDATECREATED DESC
            LIMIT 10
            """,
            person_ids + family_ids,
        )
        fam_thumb = None
        for (u,) in c.fetchall():
            fam_thumb = find_thumb(deriv_root, u)
            if fam_thumb:
                break
        ref_tiles.append((f"{len(ref_tiles)+1}. {person_name} + Family", fam_thumb))

    ref_font = load_font(22)
    ref_canvas = Image.new("RGB", (1500, 1500), (0, 0, 0))
    for idx, (lbl, tp) in enumerate(ref_tiles[:9]):
        tile = render_tile(tp, 500, 500, 32, lbl, ref_font)
        r, col = divmod(idx, 3)
        ref_canvas.paste(tile, (col * 500, r * 500))
    ref_path = out_dir / "ref_person_family.jpg"
    ref_canvas.save(ref_path, quality=92)
    print(f"Saved reference sheet: {ref_path}")

    # 4. Generate Pass 1 5x5 contact sheets
    tile_font = load_font(16)
    sheet_map = {}
    batch_size = 25
    total_sheets = (len(candidates) + batch_size - 1) // batch_size

    for s_idx in range(total_sheets):
        sheet_id = f"sheet_{s_idx + 1:03d}"
        sheet_img = Image.new("RGB", (1500, 1500), (15, 15, 15))
        chunk = candidates[s_idx * batch_size : (s_idx + 1) * batch_size]
        sheet_map[sheet_id] = {}
        for c_idx, cand in enumerate(chunk):
            cell_num = c_idx + 1
            kind_tag = "VID" if cand["kind"] == 1 else "IMG"
            lbl = f"#{cell_num:02d} {cand['date'][:10]} {kind_tag}"
            tile = render_tile(cand["thumb_path"], 300, 300, 24, lbl, tile_font)
            r, col = divmod(c_idx, 5)
            sheet_img.paste(tile, (col * 300, r * 300))
            sheet_map[sheet_id][str(cell_num)] = {
                "uuid": cand["uuid"],
                "pk": cand["pk"],
                "kind": cand["kind"],
                "date": cand["date"],
                "year": cand["year"],
                "size_bytes": cand["size_bytes"],
                "pools": cand["pools"],
                "thumb_path": cand["thumb_path"],
                "orig_filename": cand["orig_filename"],
            }
        sheet_img.save(pass1_dir / f"{sheet_id}.jpg", quality=88)

    (out_dir / "pass1_sheet_map.json").write_text(json.dumps(sheet_map, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {total_sheets} Pass 1 contact sheets in {pass1_dir}")


if __name__ == "__main__":
    main()
