#!/usr/bin/env python3
"""
Step 3.2 (Portable): Aggregate Pass 1 results and build Pass 2 zoomed 2x2 verification sheets.
"""

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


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


def render_zoom_tile(img_path: str | None, label: str, font) -> Image.Image:
    tile_w, tile_h, banner_h = 700, 700, 34
    tile = Image.new("RGB", (tile_w, tile_h), (20, 20, 20))
    draw = ImageDraw.Draw(tile)
    draw.rectangle([(0, 0), (tile_w, banner_h)], fill=(0, 0, 0))
    draw.text((8, 6), label[:68], fill=(255, 230, 0), font=font)

    if img_path and os.path.exists(img_path):
        try:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                avail_h = tile_h - banner_h
                im.thumbnail((tile_w, avail_h), Image.Resampling.LANCZOS)
                tile.paste(im, ((tile_w - im.width) // 2, banner_h + (avail_h - im.height) // 2))
        except Exception as e:
            draw.text((15, banner_h + 25), f"ERR: {e}"[:40], fill=(255, 80, 80), font=font)
    else:
        draw.text((15, banner_h + 25), "NO THUMB", fill=(255, 80, 80), font=font)

    draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(80, 80, 80), width=2)
    return tile


def main():
    parser = argparse.ArgumentParser(description="Build Pass 2 2x2 verification sheets from Pass 1 results.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--workdir", help="Working directory containing image_look/")
    group.add_argument("--config", help="Path to target_config.json")
    args = parser.parse_args()

    if args.config:
        workdir = Path(json.loads(Path(args.config).read_text(encoding="utf-8"))["workdir"]).expanduser().resolve()
    else:
        workdir = Path(args.workdir).expanduser().resolve()

    base = workdir / "image_look"
    sheet_map = json.loads((base / "pass1_sheet_map.json").read_text(encoding="utf-8"))
    results_dir = base / "pass1_results"
    pass2_dir = base / "pass2_sheets"
    pass2_dir.mkdir(parents=True, exist_ok=True)
    for old in pass2_dir.glob("zsheet_*.jpg"):
        old.unlink()

    total_candidates = sum(len(cells) for cells in sheet_map.values())
    decisions: dict[tuple[str, int], dict] = {}
    invalid_keys = []

    batch_files = sorted(results_dir.glob("batch_*.json"))
    for bf in batch_files:
        data = json.loads(bf.read_text(encoding="utf-8"))
        for m in data.get("matches", []):
            sh = str(m.get("sheet", "")).strip()
            cell = int(m.get("cell", 0))
            conf = m.get("confidence", "")
            reason = str(m.get("reason", "")).strip()
            if sh not in sheet_map or str(cell) not in sheet_map[sh]:
                invalid_keys.append((bf.name, sh, cell))
                continue
            key = (sh, cell)
            prev = decisions.get(key)
            if prev is None or (prev["confidence"] == "maybe" and conf == "high"):
                decisions[key] = {"confidence": conf, "reason": reason}

    high_items, maybe_items = [], []
    for (sh, cell), dec in decisions.items():
        meta = dict(sheet_map[sh][str(cell)])
        meta["pass1_sheet"] = sh
        meta["pass1_cell"] = cell
        meta["pass1_confidence"] = dec["confidence"]
        meta["pass1_reason"] = dec["reason"]
        if dec["confidence"] == "high":
            high_items.append(meta)
        else:
            maybe_items.append(meta)

    high_items.sort(key=lambda x: x["date"])
    maybe_items.sort(key=lambda x: x["date"])

    (base / "pass1_high.json").write_text(json.dumps(high_items, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "pass1_maybe.json").write_text(json.dumps(maybe_items, ensure_ascii=False, indent=2), encoding="utf-8")

    total_flagged = len(high_items) + len(maybe_items)
    ratio = total_flagged / max(1, total_candidates)
    print(f"Pass 1 batches: {len(batch_files)}, invalid keys skipped: {len(invalid_keys)}")
    print(f"Total candidates: {total_candidates} | Flagged: {total_flagged} ({ratio*100:.1f}%) -> high={len(high_items)}, maybe={len(maybe_items)}")
    if ratio > 0.50:
        print("WARNING: >50% of candidates flagged in Pass 1!")
    elif ratio < 0.01:
        print("WARNING: <1% of candidates flagged in Pass 1!")

    print("High by year:", sorted(Counter(x["year"] for x in high_items).items()))
    print("High by kind (0=IMG,1=VID):", Counter(x["kind"] for x in high_items))
    print("Maybe by year:", sorted(Counter(x["year"] for x in maybe_items).items()))
    print("Maybe by kind (0=IMG,1=VID):", Counter(x["kind"] for x in maybe_items))

    font = load_font(18)
    zmap = {}
    z_batch = 4
    total_zsheets = (len(maybe_items) + z_batch - 1) // z_batch
    for zs_idx in range(total_zsheets):
        zsheet_id = f"zsheet_{zs_idx + 1:03d}"
        canvas = Image.new("RGB", (1400, 1400), (15, 15, 15))
        chunk = maybe_items[zs_idx * z_batch : (zs_idx + 1) * z_batch]
        zmap[zsheet_id] = {}
        for c_idx, item in enumerate(chunk):
            cell_num = c_idx + 1
            kind_tag = "VID" if item["kind"] == 1 else "IMG"
            lbl = f"#{cell_num} {item['date'][:10]} {kind_tag} | {item['pass1_reason']}"
            tile = render_zoom_tile(item.get("thumb_path"), lbl, font)
            r, col = divmod(c_idx, 2)
            canvas.paste(tile, (col * 700, r * 700))
            zmap[zsheet_id][str(cell_num)] = item
        canvas.save(pass2_dir / f"{zsheet_id}.jpg", quality=92)

    (base / "pass2_sheet_map.json").write_text(json.dumps(zmap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {total_zsheets} Pass 2 zoomed 2x2 sheets in {pass2_dir}")


if __name__ == "__main__":
    main()
