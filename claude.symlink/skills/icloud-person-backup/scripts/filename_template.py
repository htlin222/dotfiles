#!/usr/bin/env python3
"""
osxphotos {function:...::resolve_name} filename template callback.
Reads EVENT_NAMES_JSON (from template arg or environment variable) and returns
the precomputed yyyy-mm-dd-<person>-<event-name> stem without extension.
"""

import json
import os
import re
from pathlib import Path

_CACHE: dict[str, dict] = {}


def _load_mapping(json_path: str) -> dict:
    if json_path not in _CACHE:
        p = Path(json_path).expanduser()
        _CACHE[json_path] = json.loads(p.read_text(encoding="utf-8"))
    return _CACHE[json_path]


def resolve_name(photo, options, args=None, **kwargs) -> str:
    json_path = (args or "").strip() or os.environ.get("EVENT_NAMES_JSON", "")
    if not json_path:
        raise ValueError("EVENT_NAMES_JSON path not provided via {function:...} arg or environment")
    data = _load_mapping(json_path)
    names = data.get("names", {})
    if photo.uuid in names:
        return names[photo.uuid]

    person = data.get("meta", {}).get("person_name", "person")
    d_str = photo.date.strftime("%Y-%m-%d") if getattr(photo, "date", None) else "0000-00-00"
    short_id = re.sub(r"[^A-Za-z0-9]", "", photo.uuid or "")[:6] or "item"
    return f"{d_str}-{person}-生活紀錄-{short_id}"
