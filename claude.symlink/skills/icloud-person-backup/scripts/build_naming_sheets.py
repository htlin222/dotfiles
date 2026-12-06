#!/usr/bin/env python3
"""
Step 4.1 (Portable): Merge Core Plan A + Pass 1 high + Pass 2 yes, enrich with
album & location metadata from PhotosDB, and render chronological 5x5 naming sheets.
"""

import argparse
import glob
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import osxphotos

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


def render_tile(img_path: str | None, label: str, font) -> Image.Image:
    tile_w, tile_h, banner_h = 300, 300, 24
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
            draw.text((8, banner_h + 20), f"ERR: {e}"[:28], fill=(255, 80, 80), font=font)
    else:
        draw.text((8, banner_h + 20), "NO THUMB", fill=(255, 80, 80), font=font)
    draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(60, 60, 60), width=1)
    return tile


def main():
    parser = argparse.ArgumentParser(description="Build Pass 3 chronological naming sheets with album/place metadata.")
    parser.add_argument("--config", required=True, help="Path to target_config.json")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    lib_path = Path(cfg["library"]).expanduser().resolve()
    workdir = Path(cfg["workdir"]).expanduser().resolve()
    deriv_root = lib_path / "resources" / "derivatives"

    base = workdir / "image_look"
    naming_dir = base / "naming_sheets"
    naming_dir.mkdir(parents=True, exist_ok=True)
    for old in naming_dir.glob("nsheet_*.jpg"):
        old.unlink()

    core_items = json.loads((base / "core_plan_a.json").read_text(encoding="utf-8"))
    pass1_high = json.loads((base / "pass1_high.json").read_text(encoding="utf-8")) if (base / "pass1_high.json").exists() else []
    zmap = json.loads((base / "pass2_sheet_map.json").read_text(encoding="utf-8")) if (base / "pass2_sheet_map.json").exists() else {}

    pass2_yes = []
    p2_res_dir = base / "pass2_results"
    if p2_res_dir.is_dir():
        for bf in sorted(p2_res_dir.glob("zbatch_*.json")):
            data = json.loads(bf.read_text(encoding="utf-8"))
            for v in data.get("verdicts", []):
                sh = str(v.get("sheet", "")).strip()
                cell = str(int(v.get("cell", 0)))
                if v.get("match") == "yes" and sh in zmap and cell in zmap[sh]:
                    item = dict(zmap[sh][cell])
                    item["pass2_reason"] = str(v.get("reason", "")).strip()
                    pass2_yes.append(item)

    merged: dict[str, dict] = {}
    for item in core_items:
        merged[item["uuid"]] = {
            "uuid": item["uuid"],
            "pk": item["pk"],
            "kind": item["kind"],
            "date": item["date"],
            "year": item["year"],
            "size_bytes": item["size_bytes"],
            "orig_filename": item["orig_filename"],
            "discovery": "core_plan_a",
            "sources": item.get("sources", []),
        }
    for item in pass1_high:
        u = item["uuid"]
        if u not in merged:
            merged[u] = {
                "uuid": u,
                "pk": item["pk"],
                "kind": item["kind"],
                "date": item["date"],
                "year": item["year"],
                "size_bytes": item["size_bytes"],
                "orig_filename": item["orig_filename"],
                "discovery": "plan_b_pass1_high",
                "sources": item.get("pools", []),
                "thumb_path": item.get("thumb_path"),
                "hint_reason": item.get("pass1_reason", ""),
            }
    for item in pass2_yes:
        u = item["uuid"]
        if u not in merged:
            merged[u] = {
                "uuid": u,
                "pk": item["pk"],
                "kind": item["kind"],
                "date": item["date"],
                "year": item["year"],
                "size_bytes": item["size_bytes"],
                "orig_filename": item["orig_filename"],
                "discovery": "plan_b_pass2_yes",
                "sources": item.get("pools", []),
                "thumb_path": item.get("thumb_path"),
                "hint_reason": item.get("pass2_reason", ""),
            }

    all_items = sorted(merged.values(), key=lambda x: (x["date"], x["uuid"]))
    print(f"Total confirmed assets for naming: {len(all_items)}", flush=True)

    print("Enriching album & location metadata via osxphotos...", flush=True)
    pdb = osxphotos.PhotosDB(dbfile=str(lib_path))

    for it in all_items:
        if not it.get("thumb_path"):
            it["thumb_path"] = find_thumb(deriv_root, it["uuid"])
        p_obj = pdb.get_photo(it["uuid"])
        albums = []
        place_name = ""
        if p_obj:
            albums = [
                a for a in (p_obj.albums or [])
                if a and a not in GENERIC_APP_ALBUMS and not a.startswith("progress-")
            ]
            if p_obj.place and p_obj.place.name:
                place_name = p_obj.place.name
        it["albums"] = albums
        it["place_name"] = place_name

    font = load_font(15)
    nmap = {}
    batch_size = 25
    total_sheets = (len(all_items) + batch_size - 1) // batch_size

    for s_idx in range(total_sheets):
        sheet_id = f"nsheet_{s_idx + 1:03d}"
        canvas = Image.new("RGB", (1500, 1500), (15, 15, 15))
        chunk = all_items[s_idx * batch_size : (s_idx + 1) * batch_size]
        nmap[sheet_id] = {}
        for c_idx, it in enumerate(chunk):
            cell_num = c_idx + 1
            kind_tag = "VID" if it["kind"] == 1 else "IMG"
            dt_short = it["date"][:16]  # YYYY-MM-DD HH:MM
            lbl = f"#{cell_num:02d} {dt_short} {kind_tag}"
            tile = render_tile(it.get("thumb_path"), lbl, font)
            r, col = divmod(c_idx, 5)
            canvas.paste(tile, (col * 300, r * 300))
            nmap[sheet_id][str(cell_num)] = {
                "uuid": it["uuid"],
                "date": it["date"],
                "year": it["year"],
                "kind": it["kind"],
                "albums": it["albums"],
                "place_name": it["place_name"],
                "orig_filename": it["orig_filename"],
            }
        canvas.save(naming_dir / f"{sheet_id}.jpg", quality=88)

    (base / "confirmed_items.json").write_text(json.dumps(all_items, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "naming_sheet_map.json").write_text(json.dumps(nmap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {total_sheets} naming sheets in {naming_dir}")


if __name__ == "__main__":
    main()
