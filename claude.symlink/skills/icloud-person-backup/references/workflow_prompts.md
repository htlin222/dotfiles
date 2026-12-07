# Visual Scan & Naming Workflow Prompts (`image look`)

Use either the **Antigravity `run_workflow` scripts** below or the **Claude Code equivalent** depending on the host agent.

## Contents
1. [Pass 1: Coarse Scan Prompt & `run_workflow` Script](#1-pass-1-coarse-scan)
2. [Pass 2: Zoomed Verification Prompt & `run_workflow` Script](#2-pass-2-zoomed-verification)
3. [Pass 3: Event & Scene Naming Prompt & `run_workflow` Script](#3-pass-3-event--scene-naming)
4. [Pass 4: Video Highlight Selection (`_精華秒數_mmss-mmss_`)](#4-pass-4-video-highlight-selection)
5. [Claude Code Host Adaptation](#5-claude-code-host-adaptation)

---

## 1. Pass 1: Coarse Scan

Save a workflow script substituting `WORKDIR` and `PERSON_NAME`, then execute via `run_workflow`:

```python
import json
from pathlib import Path

WORKDIR = Path("/ABS/PATH/TO/WORKDIR")
PERSON_NAME = "姆姆"

BASE = WORKDIR / "image_look"
SHEET_MAP = json.loads((BASE / "pass1_sheet_map.json").read_text(encoding="utf-8"))
SHEETS_DIR = BASE / "pass1_sheets"
REF_PATH = BASE / "ref_person_family.jpg"
RESULTS_DIR = BASE / "pass1_results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PASS1_SCHEMA = {
    "type": "object",
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sheet": {"type": "string"},
                    "cell": {"type": "integer"},
                    "confidence": {"type": "string", "enum": ["high", "maybe"]},
                    "reason": {"type": "string"},
                },
                "required": ["sheet", "cell", "confidence", "reason"],
            },
        }
    },
    "required": ["matches"],
}

sheet_ids = sorted(SHEET_MAP.keys())
batches = [(f"batch_{i // 10 + 1:02d}", sheet_ids[i : i + 10]) for i in range(0, len(sheet_ids), 10)]

async def run_batch(batch_info):
    batch_id, sids = batch_info
    out_file = RESULTS_DIR / f"{batch_id}.json"
    if out_file.exists():
        return f"{batch_id}: CACHED"
    sheets_block = "\n".join(
        f"- `{sid}` (cells 1..{len(SHEET_MAP[sid])}): {SHEETS_DIR / (sid + '.jpg')}"
        for sid in sids
    )
    prompt = f"""Perform Pass 1 (High-Recall Coarse Visual Scan) to find every photo/video frame containing **{PERSON_NAME}**.

1. Read reference image first: {REF_PATH}
2. Read ALL {len(sids)} contact sheets (3-4 per turn in parallel):
{sheets_block}
3. For each populated cell #01..#25:
   - `"high"`: {PERSON_NAME} is clearly present (face match, infant/baby match with family, or unmistakable same-scene continuity).
   - `"maybe"`: might be present (back of head, side profile, mask/hat, distant group/school shot, ambiguous video frame).
   - OMIT tiles that clearly do NOT contain {PERSON_NAME} (scenery, food, adults only, different child, screenshots).
   Do NOT mark unsure group/classmate shots as `"high"` — mark `"maybe"` for Pass 2 zoom."""
    res = await agent(prompt=prompt, schema=PASS1_SCHEMA, role=f"Pass1 {batch_id}", type_name="self", model="flash")
    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{batch_id}: {len(res.get('matches', []))} matches"

for w_idx in range(0, len(batches), 6):
    await parallel(batches[w_idx : w_idx + 6], run_batch)
```

---

## 2. Pass 2: Zoomed Verification

Run after `build_pass2_sheets.py` creates `pass2_sheets/zsheet_*.jpg`:

```python
import json
from pathlib import Path

WORKDIR = Path("/ABS/PATH/TO/WORKDIR")
PERSON_NAME = "姆姆"

BASE = WORKDIR / "image_look"
ZMAP = json.loads((BASE / "pass2_sheet_map.json").read_text(encoding="utf-8"))
ZSHEETS_DIR = BASE / "pass2_sheets"
REF_PATH = BASE / "ref_person_family.jpg"
RESULTS_DIR = BASE / "pass2_results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

PASS2_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sheet": {"type": "string"},
                    "cell": {"type": "integer"},
                    "match": {"type": "string", "enum": ["yes", "no"]},
                    "reason": {"type": "string"},
                },
                "required": ["sheet", "cell", "match", "reason"],
            },
        }
    },
    "required": ["verdicts"],
}

zsheet_ids = sorted(ZMAP.keys())
batches = [(f"zbatch_{i // 10 + 1:02d}", zsheet_ids[i : i + 10]) for i in range(0, len(zsheet_ids), 10)]

async def run_zbatch(batch_info):
    batch_id, sids = batch_info
    out_file = RESULTS_DIR / f"{batch_id}.json"
    if out_file.exists():
        return f"{batch_id}: CACHED"
    sheets_block = "\n".join(
        f"- `{sid}` (cells 1..{len(ZMAP[sid])}): {ZSHEETS_DIR / (sid + '.jpg')}"
        for sid in sids
    )
    prompt = f"""Perform Pass 2 (High-Precision 2x2 Zoomed Verification) for **{PERSON_NAME}**.

1. Read reference image: {REF_PATH}
2. Read ALL {len(sids)} zoomed 2x2 sheets:
{sheets_block}
3. Return strict `"yes"` or `"no"` for EVERY populated cell (1..4):
   - `"yes"`: clear match or genuine back/side/distant shot clearly showing {PERSON_NAME}.
   - `"no"`: different child/classmate, adults only, scenery, or unrelated frame."""
    res = await agent(prompt=prompt, schema=PASS2_SCHEMA, role=f"Pass2 {batch_id}", type_name="self", model="flash")
    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{batch_id}: {len(res.get('verdicts', []))} verdicts"

for w_idx in range(0, len(batches), 6):
    await parallel(batches[w_idx : w_idx + 6], run_zbatch)
```

---

## 3. Pass 3: Event & Scene Naming

Run after `build_naming_sheets.py` creates `naming_sheets/nsheet_*.jpg` and `naming_sheet_map.json`:

```python
import json
from pathlib import Path

WORKDIR = Path("/ABS/PATH/TO/WORKDIR")
PERSON_NAME = "姆姆"

BASE = WORKDIR / "image_look"
NMAP = json.loads((BASE / "naming_sheet_map.json").read_text(encoding="utf-8"))
NSHEETS_DIR = BASE / "naming_sheets"
RESULTS_DIR = BASE / "naming_results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

NAMING_SCHEMA = {
    "type": "object",
    "properties": {
        "names": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "sheet": {"type": "string"},
                    "cell": {"type": "integer"},
                    "event_name": {"type": "string"},
                },
                "required": ["sheet", "cell", "event_name"],
            },
        }
    },
    "required": ["names"],
}

nsheet_ids = sorted(NMAP.keys())
batches = [(f"nbatch_{i // 10 + 1:02d}", nsheet_ids[i : i + 10]) for i in range(0, len(nsheet_ids), 10)]

async def run_nbatch(batch_info):
    batch_id, sids = batch_info
    out_file = RESULTS_DIR / f"{batch_id}.json"
    if out_file.exists():
        return f"{batch_id}: CACHED"
    lines = []
    for sid in sids:
        lines.append(f"\nSheet `{sid}`: {NSHEETS_DIR / (sid + '.jpg')}")
        for cnum, meta in NMAP[sid].items():
            albs = ",".join(meta.get("albums") or [])
            loc = meta.get("place_name") or ""
            ctx = " | ".join(x for x in [f"albums={albs}" if albs else "", f"loc={loc}" if loc else ""] if x)
            lines.append(f"  #{int(cnum):02d} {meta['date'][:16]} {('VID' if meta['kind']==1 else 'IMG')}" + (f" [{ctx}]" if ctx else ""))
    context_block = "\n".join(lines)
    prompt = f"""Assign a short Traditional Chinese `event_name` (3 to 12 chars, NO date and NO '{PERSON_NAME}' prefix) for EVERY populated cell across these {len(sids)} naming sheets:

Rules:
- Known event (when `albums`, `loc`, and image clearly indicate an occasion) -> concise event phrase (e.g. 京都神社散步, 台北足球大會, 過年合照, 象山看101, 生日切蛋糕).
- Uncertain event or uninformative/date-only/nickname album -> describe concisely what is happening visually in the frame (e.g. 新生兒睡覺, 粉紅包巾睡覺, 公園盪鞦韆, 吃拉麵, 客廳玩積木, 搭捷運跟阿公聊天).
- Consecutive shots from the same moment/activity MUST reuse the exact same `event_name` so collision numbering appends `-01`, `-02`.
- Output ONLY clean Traditional Chinese characters (no `/ \\ : * ? " < > |` or English unless part of a proper place name).
{context_block}"""
    res = await agent(prompt=prompt, schema=NAMING_SCHEMA, role=f"Naming {batch_id}", type_name="self", model="flash")
    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{batch_id}: {len(res.get('names', []))} named"

for w_idx in range(0, len(batches), 6):
    await parallel(batches[w_idx : w_idx + 6], run_nbatch)
```

---

## 4. Pass 4: Video Highlight Selection

Run after `build_video_filmstrips.py` creates `video_highlights/filmstrip_map.json` (incremental across video batches: skips any `vid_id` already saved under `video_highlights/results/`):

```python
import json
from pathlib import Path

WORKDIR = Path("/ABS/PATH/TO/WORKDIR")
PERSON_NAME = "姆姆"

VH_DIR = WORKDIR / "video_highlights"
FMAP = json.loads((VH_DIR / "filmstrip_map.json").read_text(encoding="utf-8"))
RESULTS_DIR = VH_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

HIGHLIGHT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "vid_id": {"type": "string"},
                    "start_sec": {"type": "integer"},
                    "end_sec": {"type": "integer"},
                    "reason": {"type": "string"},
                },
                "required": ["vid_id", "start_sec", "end_sec", "reason"],
            },
        }
    },
    "required": ["verdicts"],
}

done_ids = {
    it["vid_id"]
    for rf in sorted(RESULTS_DIR.glob("vbatch_*.json"))
    for it in json.loads(rf.read_text(encoding="utf-8")).get("verdicts", [])
    if it.get("vid_id")
}
todo_ids = [vid for vid in sorted(FMAP.keys()) if vid not in done_ids]
next_num = len(list(RESULTS_DIR.glob("vbatch_*.json"))) + 1
batches = [(f"vbatch_{next_num + i // 8:03d}", todo_ids[i : i + 8]) for i in range(0, len(todo_ids), 8)]

async def run_vbatch(batch_info):
    batch_id, vids = batch_info
    out_file = RESULTS_DIR / f"{batch_id}.json"
    vids_block = "\n".join(
        f"- `{vid}` | file=`{FMAP[vid]['filename']}` | duration={FMAP[vid]['duration_sec']}s ({FMAP[vid]['duration_mmss']}) | "
        f"grid={FMAP[vid]['grid']} | loudest_audio=[{', '.join(FMAP[vid].get('audio_peaks') or ['none'])}] | filmstrip={FMAP[vid]['filmstrip_path']}"
        for vid in vids
    )
    prompt = f"""Inspect {len(vids)} video filmstrips of **{PERSON_NAME}** and pick the single best highlight clip (`start_sec` to `end_sec`, typically 5-12 seconds) for each video.

1. Read ALL {len(vids)} filmstrip JPEGs:
{vids_block}
2. Use the tile timestamps (`#01 MM:SS`, ...) and `loudest_audio` hints to pick `start_sec`, `end_sec`, and a concise Traditional Chinese `reason` (4-15 chars). Return ALL {len(vids)} entries via `finish`."""
    res = await agent(prompt=prompt, schema=HIGHLIGHT_SCHEMA, role=f"VideoHighlight {batch_id}", type_name="self", model="flash")
    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{batch_id}: {len(res.get('verdicts', []))} picked"

for w_idx in range(0, len(batches), 6):
    await parallel(batches[w_idx : w_idx + 6], run_vbatch)
```

---

## 5. Claude Code Host Adaptation

When running inside **Claude Code** (which has `Read` and `Agent` tools instead of Antigravity's `run_workflow`):
1. Launch parallel subagents (e.g. 5–6 `Agent` calls per turn, 10 sheets per subagent) with the exact prompts above, instructing each subagent to write its JSON output directly to `<workdir>/image_look/pass1_results/batch_XX.json` (or `pass2_results/zbatch_XX.json`, `naming_results/nbatch_XX.json`, `video_highlights/results/vbatch_XXX.json`) using the exact same JSON schemas (`{"matches": [...]}` / `{"verdicts": [...]}` / `{"names": [...]}`).
2. For small libraries (<15 sheets), inspect sheets directly with `Read` and write the result JSON files without spawning subagents.
