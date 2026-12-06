#!/usr/bin/env python3
"""Display subscription quota windows in Herdr's terminal popup."""

import curses
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


PROVIDERS = {"codex": "Codex", "claude": "Claude", "antigravity": "AGY", "grok": "Grok"}
WINDOW_LABELS = {
    "weekly": "週",
    "session": "Session",
    "monthly": "月",
    "antigravity-quota-summary-gemini-weekly": "Gemini 週",
    "antigravity-quota-summary-gemini-5h": "Gemini 5h",
}
REFRESH_SECONDS = 60


def cache_path():
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return root / "herdr" / "ai-quota.json"


def read_cache():
    try:
        cache = json.loads(cache_path().read_text())
        providers = cache["providers"]
        updated_at = float(cache["updatedAt"])
        if isinstance(providers, dict) and math.isfinite(updated_at):
            return providers, updated_at
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}, None


def write_cache(data, updated_at):
    path = cache_path()
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            json.dump({"updatedAt": updated_at, "providers": data}, temporary)
        temporary_path.replace(path)
    except OSError:
        pass  # A read-only cache must not prevent the popup from working.
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def fetch():
    home = Path.home()
    bin_dirs = (home / ".local/bin", home / ".grok/bin", Path("/opt/homebrew/bin"))
    path = os.pathsep.join([*(str(directory) for directory in bin_dirs), os.defpath,
                            os.environ.get("PATH", "")])
    codexbar = shutil.which("codexbar", path=path)
    if codexbar is None:
        return None, "找不到 CodexBar CLI"
    try:
        result = subprocess.run(
            [codexbar, "dashboard", "--no-cost", "--identity", "redacted", "--timeout", "25"],
            env={**os.environ, "PATH": path}, capture_output=True, text=True, timeout=30,
            check=True,
        )
        snapshot = json.loads(result.stdout)
        return {
            provider["id"]: {
                "windows": [{field: window[field] for field in (
                    "kind", "label", "idle", "remainingPercent", "usedPercent", "resetAt",
                ) if field in window} for window in provider.get("windows", [])],
                "failed": bool(provider.get("error")),
                "loginRequired": "grok login" in str((provider.get("error") or {}).get("message", "")).lower(),
            }
            for provider in snapshot["providers"] if provider["id"] in PROVIDERS
        }, None
    except subprocess.TimeoutExpired:
        return None, "更新逾時"
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        return None, "無法讀取 CodexBar 額度"


def reset_text(value, now):
    if not value:
        return ""
    try:
        reset_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        seconds = round((reset_at - now).total_seconds())
    except (TypeError, ValueError):
        return ""
    if seconds <= 0:
        return "等待重置資料"
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes = seconds // 60
    if days:
        delay = f"{days}天{hours}時" if hours else f"{days}天"
    elif hours:
        delay = f"{hours}時{minutes}分"
    else:
        delay = f"{minutes}分" if minutes else "不到1分"
    return f"{delay}後重置"


def quota_windows(provider_id, info, now):
    if not info:
        yield "等待額度資料", None, None, ""
        return
    windows = sorted(
        (window for window in info.get("windows", []) if not window.get("idle")),
        key=lambda window: not (window.get("kind") == "weekly"
                                or window.get("kind", "").endswith("-weekly")),
    )
    if not windows:
        status = "需要 Grok 登入" if info.get("loginRequired") else "暫無額度資料"
        yield status, None, None, ""
        return
    for index, window in enumerate(windows):
        kind = window.get("kind", "")
        period = WINDOW_LABELS.get(kind, window.get("label") or "額度")
        if provider_id == "grok" and kind == "session":
            period = "訂閱額度"
        reset = "更新失敗" if index == 0 and info.get("refreshFailed") else reset_text(window.get("resetAt"), now)
        yield period, window.get("remainingPercent"), window.get("usedPercent"), reset


def usage_text(remaining, used):
    if remaining is None:
        return ""
    usage = f"剩{remaining:.0f}%"
    if used is not None:
        usage += f"／用{used:.0f}%"
    return usage


def content(data):
    now = datetime.now(timezone.utc)
    return "\n".join(
        "  ".join(filter(None, (name, period, usage_text(remaining, used), reset)))
        for key, name in PROVIDERS.items()
        for period, remaining, used, reset in quota_windows(key, data.get(key), now)
    )


def cell_width(text):
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1
               for char in text if not unicodedata.combining(char))


def fit(text, width):
    if width <= 0:
        return ""
    if cell_width(text) > width:
        while cell_width(text) >= width:
            text = text[:-1]
        text += "…"
    return text + " " * (width - cell_width(text))


def draw(screen, data, details, offset, colors):
    height, width = screen.getmaxyx()
    now = datetime.now(timezone.utc)
    rows = [(name, *window) for key, name in PROVIDERS.items()
            for window in quota_windows(key, data.get(key), now)]
    inner_width = width - 2
    visible_rows = max(1, height - 4)
    max_offset = max(0, len(rows) - visible_rows)
    offset = min(max_offset, max(0, offset))

    def centered(y, text, style):
        text = fit(text, min(inner_width, cell_width(text)))
        screen.addstr(y, max(0, (width - cell_width(text)) // 2), text, style)

    screen.erase()
    if height < 5 or width < 24:
        centered(0, "AI 額度 · q 離開", curses.A_BOLD)
        screen.refresh()
        return offset

    grid_width = min(70, inner_width)
    left = (width - grid_width) // 2
    period_width = min(12, max(7, grid_width - 37))
    meter_width = min(14, max(3, grid_width - 40))
    usage_width = 14
    normal = curses.A_NORMAL
    muted = curses.A_DIM
    cyan = colors.get(curses.COLOR_CYAN, 0)
    centered(0, "AI 額度", curses.A_BOLD | cyan)
    centered(1, details, muted)
    previous = None
    for y, (name, period, remaining, used, reset) in enumerate(rows[offset:offset + visible_rows], 3):
        screen.move(y, left)
        screen.addstr(fit(name if name != previous else "", 6) + "  ", curses.A_BOLD | cyan)
        previous = name
        if remaining is None:
            screen.addstr(fit(period, grid_width - 8), muted)
            continue
        screen.addstr(fit(period, period_width) + "  ", normal)
        shade = curses.COLOR_GREEN if remaining >= 40 else curses.COLOR_YELLOW if remaining >= 15 else curses.COLOR_RED
        filled = round(meter_width * max(0, min(100, remaining)) / 100)
        if filled:
            screen.addstr("━" * filled, curses.A_BOLD | colors.get(shade, 0))
        if filled < meter_width:
            screen.addstr("┄" * (meter_width - filled), muted if filled else colors.get(shade, 0) | muted)
        screen.addstr("  " + fit(usage_text(remaining, used), min(usage_width, width - screen.getyx()[1] - 3)))
        space = left + grid_width - screen.getyx()[1]
        if space > 2 and reset:
            screen.addstr("  " + fit(reset, space - 2), muted)
    controls = "↑↓ 捲動  ·  " if max_offset else ""
    centered(height - 1, controls + "r 更新  ·  q 離開", cyan)
    screen.refresh()
    return offset


def popup(screen):
    curses.curs_set(0)
    screen.keypad(True)
    screen.timeout(200)
    colors = {}
    if curses.has_colors():
        curses.use_default_colors()
        for index, foreground in enumerate((curses.COLOR_CYAN, curses.COLOR_GREEN,
                                            curses.COLOR_YELLOW, curses.COLOR_RED), 1):
            curses.init_pair(index, foreground, -1)
            colors[foreground] = curses.color_pair(index)
    data, updated_at = read_cache()
    error = None
    age = max(0, time.time() - updated_at) if updated_at is not None else REFRESH_SECONDS
    next_refresh = time.monotonic() + max(0, REFRESH_SECONDS - age)
    from_cache = updated_at is not None
    results = queue.Queue()
    pending = False
    offset = 0

    def refresh():
        results.put(fetch())

    while True:
        now = time.monotonic()
        if pending and not results.empty():
            snapshot, error = results.get_nowait()
            if snapshot is not None:
                for key, info in snapshot.items():
                    if info["failed"] and data.get(key, {}).get("windows"):
                        data[key]["refreshFailed"] = True
                    else:
                        data[key] = info
                if any(not info["failed"] for info in snapshot.values()):
                    updated_at = time.time()
                    from_cache = False
                    write_cache(data, updated_at)
                elif updated_at is not None:
                    error = "更新失敗"
            pending = False
            next_refresh = now + REFRESH_SECONDS
        if not pending and now >= next_refresh:
            threading.Thread(target=refresh, daemon=True).start()
            pending = True

        status = "更新中…" if pending else f"{math.ceil(next_refresh - now)}秒後自動更新"
        updated = time.strftime("%H:%M:%S", time.localtime(updated_at)) if updated_at is not None else ""
        if updated and from_cache:
            updated = f"快取 {updated}"
        details = "  ·  ".join(part for part in (updated, error, status) if part)
        offset = draw(screen, data, details, offset, colors)
        key = screen.getch()
        if key in (ord("q"), 27):
            return
        if key == ord("r"):
            next_refresh = 0
        if key in (curses.KEY_UP, ord("k")):
            offset -= 1
        if key in (curses.KEY_DOWN, ord("j")):
            offset += 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--once"]:
        data, error = fetch()
        if not error and any(not info["failed"] for info in data.values()):
            write_cache(data, time.time())
        print(error or content(data))
        sys.exit(int(error is not None))
    curses.wrapper(popup)
