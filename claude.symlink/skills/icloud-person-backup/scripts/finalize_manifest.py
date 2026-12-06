#!/usr/bin/env python3
"""
Step 4.2 (Portable): Aggregate Core Plan A + Pass 1/2 + Pass 3 event names,
apply sanitization & deterministic collision numbering, spot-check, and write uuids_v2 batches.
"""

import argparse
import json
import os
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps


def load_font(size: int):
    for fp in [
        "/System/Library/Fonts/PingFang.ttc",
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


def sanitize_event_name(raw: str, person_name: str) -> str:
    s = (raw or "").strip()
    # Strip duplicated date prefixes or person name if model echoed them
    s = re.sub(r"^\d{4}[-_/]\d{2}[-_/]\d{2}[-_\s]*", "", s)
    if person_name:
        s = re.sub(rf"^{re.escape(person_name)}[-_\s]*", "", s)
    # Remove filesystem-illegal and control chars
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", s)
    # Replace whitespace with hyphen, collapse hyphens
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-_.")
    if len(s) > 24:
        s = s[:24].rstrip("-_.")
    return s or "生活紀錄"


def render_tile(img_path: str | None, label: str, font) -> Image.Image:
    tile_w, tile_h, banner_h = 300, 300, 26
    tile = Image.new("RGB", (tile_w, tile_h), (20, 20, 20))
    draw = ImageDraw.Draw(tile)
    draw.rectangle([(0, 0), (tile_w, banner_h)], fill=(0, 0, 0))
    draw.text((4, 4), label[:28], fill=(255, 230, 0), font=font)
    if img_path and os.path.exists(img_path):
        try:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                avail_h = tile_h - banner_h
                im.thumbnail((tile_w, avail_h), Image.Resampling.LANCZOS)
                tile.paste(im, ((tile_w - im.width) // 2, banner_h + (avail_h - im.height) // 2))
        except Exception as e:
            draw.text((8, banner_h + 20), f"ERR: {e}"[:28], fill=(255, 80, 80), font=font)
    draw.rectangle([(0, 0), (tile_w - 1, tile_h - 1)], outline=(60, 60, 60), width=1)
    return tile


def main():
    parser = argparse.ArgumentParser(description="Finalize manifest, event names, spot-check, and export batches.")
    parser.add_argument("--config", required=True, help="Path to target_config.json")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    person_name = cfg["person_name"]
    workdir = Path(cfg["workdir"]).expanduser().resolve()
    base = workdir / "image_look"
    uuid_v2_dir = workdir / "uuids_v2"
    uuid_v2_dir.mkdir(parents=True, exist_ok=True)
    for old in uuid_v2_dir.glob("*.txt"):
        old.unlink()

    all_items = json.loads((base / "confirmed_items.json").read_text(encoding="utf-8"))
    nmap = json.loads((base / "naming_sheet_map.json").read_text(encoding="utf-8"))

    raw_events: dict[str, str] = {}
    naming_dir = base / "naming_results"
    if naming_dir.is_dir():
        for bf in sorted(naming_dir.glob("nbatch_*.json")):
            data = json.loads(bf.read_text(encoding="utf-8"))
            for row in data.get("names", []):
                sh = str(row.get("sheet", "")).strip()
                cell = str(int(row.get("cell", 0)))
                if sh in nmap and cell in nmap[sh]:
                    u = nmap[sh][cell]["uuid"]
                    raw_events[u] = str(row.get("event_name", "")).strip()

    # Assign sanitized event_name and group for deterministic collision numbering
    fallback_count = 0
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for it in all_items:
        day_str = it["date"][:10] if len(it["date"]) >= 10 and it["date"][0].isdigit() else "0000-00-00"
        raw = raw_events.get(it["uuid"], "")
        if not raw:
            fallback_count += 1
        clean_ev = sanitize_event_name(raw, person_name)
        it["day_str"] = day_str
        it["event_name"] = clean_ev
        groups[(day_str, clean_ev)].append(it)

    event_names_map: dict[str, str] = {}
    for (day_str, clean_ev), grp in groups.items():
        grp.sort(key=lambda x: (x["date"], x["uuid"]))
        if len(grp) == 1:
            stem = f"{day_str}-{person_name}-{clean_ev}"
            grp[0]["export_stem"] = stem
            event_names_map[grp[0]["uuid"]] = stem
        else:
            width = max(2, len(str(len(grp))))
            for idx, it in enumerate(grp, 1):
                stem = f"{day_str}-{person_name}-{clean_ev}-{idx:0{width}d}"
                it["export_stem"] = stem
                event_names_map[it["uuid"]] = stem

    all_items.sort(key=lambda x: (x["date"], x["uuid"]))
    (base / "event_names.json").write_text(
        json.dumps({"meta": {"person_name": person_name}, "names": event_names_map}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Stats & Pass 2 rejection count
    pass2_no = 0
    p2_dir = base / "pass2_results"
    if p2_dir.is_dir():
        for bf in sorted(p2_dir.glob("zbatch_*.json")):
            data = json.loads(bf.read_text(encoding="utf-8"))
            pass2_no += sum(1 for v in data.get("verdicts", []) if v.get("match") == "no")

    by_year = defaultdict(lambda: {"photos": 0, "videos": 0, "photo_bytes": 0, "video_bytes": 0})
    by_discovery = Counter()
    pool_rescues = Counter()
    plan_b_additions = []

    for it in all_items:
        yr = str(it["year"])
        sz = it["size_bytes"] or 0
        if it["kind"] == 0:
            by_year[yr]["photos"] += 1
            by_year[yr]["photo_bytes"] += sz
        else:
            by_year[yr]["videos"] += 1
            by_year[yr]["video_bytes"] += sz
        by_discovery[it["discovery"]] += 1
        if it["discovery"].startswith("plan_b"):
            plan_b_additions.append(it)
            for p in it.get("sources", []):
                pool_rescues[p] += 1

    # Spotcheck 5x5 contact sheet of 25 random Plan B additions with their assigned event names
    rng = random.Random(42)
    sample_b = rng.sample(plan_b_additions, min(25, len(plan_b_additions)))
    sample_b.sort(key=lambda x: x["date"])
    font = load_font(13)
    canvas = Image.new("RGB", (1500, 1500), (15, 15, 15))
    spotcheck_meta = []
    for idx, it in enumerate(sample_b):
        src = "P1" if it["discovery"] == "plan_b_pass1_high" else "P2"
        lbl = f"#{idx+1:02d}[{src}] {it['export_stem']}"
        tile = render_tile(it.get("thumb_path"), lbl, font)
        r, col = divmod(idx, 5)
        canvas.paste(tile, (col * 300, r * 300))
        spotcheck_meta.append({
            "cell": idx + 1,
            "uuid": it["uuid"],
            "date": it["date"],
            "kind": it["kind"],
            "discovery": it["discovery"],
            "sources": it.get("sources", []),
            "export_stem": it["export_stem"],
            "hint_reason": it.get("hint_reason", ""),
        })
    canvas.save(base / "spotcheck_plan_b_additions.jpg", quality=90)
    (base / "spotcheck_meta.json").write_text(json.dumps(spotcheck_meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build export batches: split years >4 GB into photos and <=6 GB video chunks
    by_yr_items: dict[int, list[dict]] = defaultdict(list)
    for it in all_items:
        by_yr_items[it["year"]].append(it)

    batches: dict[str, list[dict]] = {}
    max_video_chunk_bytes = 6 * (1024 ** 3)
    split_threshold_bytes = 4 * (1024 ** 3)

    for yr in sorted(by_yr_items.keys(), reverse=True):
        yr_items = by_yr_items[yr]
        yr_label = str(yr) if yr > 0 else "other"
        total_yr_bytes = sum(x["size_bytes"] or 0 for x in yr_items)
        vids = [x for x in yr_items if x["kind"] == 1]
        imgs = [x for x in yr_items if x["kind"] == 0]

        if total_yr_bytes <= split_threshold_bytes or not vids:
            batches[f"{yr_label}_all"] = yr_items
        else:
            if imgs:
                batches[f"{yr_label}_photos"] = imgs
            vid_bytes = sum(x["size_bytes"] or 0 for x in vids)
            if vid_bytes <= max_video_chunk_bytes:
                batches[f"{yr_label}_videos"] = vids
            else:
                chunk, acc, part = [], 0, 1
                for v in vids:
                    vsz = v["size_bytes"] or 0
                    if chunk and acc + vsz > max_video_chunk_bytes:
                        batches[f"{yr_label}_videos_p{part}"] = chunk
                        part += 1
                        chunk, acc = [v], vsz
                    else:
                        chunk.append(v)
                        acc += vsz
                if chunk:
                    batches[f"{yr_label}_videos_p{part}"] = chunk

    batch_stats = {}
    for bname, items in batches.items():
        if not items:
            continue
        p = uuid_v2_dir / f"{bname}.txt"
        p.write_text("\n".join(x["uuid"] for x in items) + "\n", encoding="utf-8")
        tot_b = sum(x["size_bytes"] or 0 for x in items)
        batch_stats[bname] = {
            "count": len(items),
            "photos": sum(1 for x in items if x["kind"] == 0),
            "videos": sum(1 for x in items if x["kind"] == 1),
            "total_bytes": tot_b,
            "total_gb": round(tot_b / (1024 ** 3), 3),
        }

    audit = {
        "person_name": person_name,
        "total_items": len(all_items),
        "total_photos": sum(1 for x in all_items if x["kind"] == 0),
        "total_videos": sum(1 for x in all_items if x["kind"] == 1),
        "total_gb": round(sum(x["size_bytes"] or 0 for x in all_items) / (1024 ** 3), 3),
        "naming_fallback_count": fallback_count,
        "by_discovery": dict(by_discovery),
        "plan_b_pool_rescues": dict(pool_rescues),
        "pass2_rejected_count": pass2_no,
        "by_year": dict(sorted(by_year.items())),
        "batches": batch_stats,
        "items": {it["uuid"]: {k: v for k, v in it.items() if k != "thumb_path"} for it in all_items},
    }
    (base / "final_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== Final Manifest & Naming Summary ===")
    print(f"Total merged items: {audit['total_items']} (P={audit['total_photos']}, V={audit['total_videos']}, {audit['total_gb']} GB)")
    print(f"Naming fallback count: {fallback_count}/{len(all_items)}")
    print("By discovery:", audit["by_discovery"])
    print("Plan B pool rescues:", audit["plan_b_pool_rescues"])
    print("Pass 2 rejected ('no'):", audit["pass2_rejected_count"])
    print("Batches written to uuids_v2/:")
    for bname, st in batch_stats.items():
        print(f"  {bname:<18}: {st['count']:4d} items (P={st['photos']}, V={st['videos']}) ~{st['total_gb']:.2f} GB")


if __name__ == "__main__":
    main()
