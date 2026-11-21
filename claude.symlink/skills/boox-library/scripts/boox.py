#!/usr/bin/env python3
"""BOOX Drop library CLI — CRUD the e-reader's 圖書館 (books + shelves) over LAN.

Talks to the BOOX "傳書 / BOOX Drop" HTTP server running on the device
(default http://192.168.0.235:8085, override with $BOOX_HOST).
Stdlib only. All output is JSON unless noted.
"""

import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HOST = os.environ.get("BOOX_HOST", "http://192.168.0.235:8085").rstrip("/")
SENDER = "claude"
ROOT = "null"  # selectedMap key for books not in any shelf


def call(
    method, path, args=None, body=None, raw=None, ctype="application/json", timeout=60
):
    url = HOST + path
    if args is not None:
        v = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
        url += "?" + urllib.parse.urlencode({"args": v})
    data = (
        raw
        if raw is not None
        else (
            json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        )
    )
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": ctype}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} {method} {path}: {e.read().decode()[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"cannot reach {HOST} ({e.reason}) — is BOOX Drop open on the device?")
    try:
        return json.loads(text)
    except ValueError:
        return text


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def book_row(b):
    m = b["metadata"]
    return {
        "id": m["idString"],
        "title": b.get("title") or m.get("title") or m["name"],
        "author": m.get("authors", ""),
        "format": b.get("upperCaseFormat"),
        "progress": b.get("progressPercent"),
        "size": m.get("fileOriginSize"),
    }


def shelf_row(s):
    return {
        "id": s["idString"],
        "name": s["library"]["name"],
        "books": s.get("childCount"),
    }


def list_raw(
    shelf=None, query=None, limit=1000, offset=0, sort="CreationTime", order="Desc"
):
    a = {
        "limit": limit,
        "offset": offset,
        "libraryUniqueId": shelf,
        "sortBy": sort,
        "order": order,
    }
    if query:
        a["query"] = query
    return call("GET", "/api/library", a)


def shelves():
    # Shelves share the list's pagination (shelves come first), so limit must cover them.
    return list_raw(limit=1000)["visibleLibraryList"]


def find_shelf(name_or_id):
    for s in shelves():
        if name_or_id in (s["idString"], s["library"]["name"]):
            return s
    sys.exit(f"no shelf named/id '{name_or_id}'")


def shelf_id(name_or_id):
    """None/'' /'root' -> None, else resolve name -> idString."""
    if name_or_id in (None, "", "root", ROOT):
        return None
    return find_shelf(name_or_id)["idString"]


# ---------- commands ----------


def cmd_device(a):
    out(call("GET", "/api/device"))


def cmd_ls(a):
    d = list_raw(shelf_id(a.shelf), a.query, a.limit, a.offset, a.sort, a.order)
    out(
        {
            "bookCount": d["bookCount"],
            "shelfCount": d["libraryCount"],
            "shelves": [shelf_row(s) for s in d["visibleLibraryList"]],
            "books": [book_row(b) for b in d["visibleBookList"]],
        }
    )


def cmd_shelves(a):
    out([shelf_row(s) for s in shelves()])


def cmd_mkshelf(a):
    r = call(
        "POST", "/api/library", body={"parent": shelf_id(a.parent), "name": a.name}
    )
    out({"id": r["data"]["idString"], "name": r["data"]["name"]})


def cmd_rnshelf(a):
    sid = shelf_id(a.shelf)
    out(
        call(
            "POST",
            "/api/library/rename",
            body={"idString": sid, "file": sid, "name": a.name},
        )
    )


def cmd_rmshelf(a):
    # Body must be the inner `library` object; books inside go back to root (files are kept).
    lib = dict(find_shelf(a.shelf)["library"], dir=True)
    out(call("POST", "/api/library/delete", body=lib))


def cmd_upload(a):
    parent = shelf_id(a.shelf)
    for path in a.files:
        b = "----boox" + uuid.uuid4().hex
        fields = [("sender", SENDER)] + ([("parent", parent)] if parent else [])
        parts = [
            f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            for k, v in fields
        ]
        name = os.path.basename(path)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            parts.append(
                f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n".encode()
                + f.read()
                + b"\r\n"
            )
        parts.append(f"--{b}--\r\n".encode())
        r = call(
            "POST",
            "/api/library/upload",
            raw=b"".join(parts),
            ctype=f"multipart/form-data; boundary={b}",
            timeout=600,
        )
        print(json.dumps({"uploaded": r["data"]["idString"]}, ensure_ascii=False))


def cmd_rename(a):
    out(
        call(
            "POST",
            "/api/storage/rename",
            body={"idString": a.book, "file": a.book, "name": a.name},
        )
    )


def move(books, dest, src=None):
    dest_id = shelf_id(dest)
    body = {
        "library": {"name": dest or "root", "idString": dest_id},
        "force": False,
        "map": {
            "selectedMap": {
                (shelf_id(src) or ROOT): {
                    "count": 0,
                    "selectedAllMode": False,
                    "selectedList": books,
                }
            }
        },
    }
    return call("POST", "/api/library/move", body=body)


def cmd_mv(a):
    out(move(a.books, a.to, a.src))


def cmd_get(a):
    url = (
        HOST
        + "/api/storage/file?args="
        + urllib.parse.quote(a.book)
        + "&sender="
        + SENDER
    )
    dest = a.out or os.path.basename(a.book)
    with urllib.request.urlopen(url, timeout=600) as r, open(dest, "wb") as f:
        f.write(r.read())
    out({"saved": os.path.abspath(dest)})


def cmd_rm(a):
    # Deletes the FILE from the device. batDelete also drops the library index entry.
    body = {
        "selectedMap": {
            (shelf_id(a.src) or ROOT): {
                "count": 0,
                "selectedAllMode": False,
                "selectedList": a.books,
            }
        }
    }
    out(call("POST", "/api/storage/batDelete", body=body))


def cmd_apply(a):
    """Apply {"shelf name": ["book id", ...]} — creates missing shelves, moves root books in."""
    plan = json.load(open(a.plan))
    existing = {s["library"]["name"]: s["idString"] for s in shelves()}
    for name, books in plan.items():
        if name not in existing:
            existing[name] = call(
                "POST", "/api/library", body={"parent": None, "name": name}
            )["data"]["idString"]
            time.sleep(0.5)
        for i in range(0, len(books), 50):
            r = move(books[i : i + 50], existing[name], a.src)
            print(
                json.dumps(
                    {
                        "shelf": name,
                        "moved": len(books[i : i + 50]),
                        "ok": r.get("successful"),
                    },
                    ensure_ascii=False,
                )
            )


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("device", help="device info / connectivity check").set_defaults(
        fn=cmd_device
    )
    q = sp.add_parser("ls", help="list books (+shelves) at root or inside a shelf")
    q.add_argument("--shelf", help="shelf name or id (default: root)")
    q.add_argument("-q", "--query", help="title search")
    q.add_argument("--limit", type=int, default=1000)
    q.add_argument("--offset", type=int, default=0)
    q.add_argument("--sort", default="CreationTime", help="CreationTime | Name | ...")
    q.add_argument("--order", default="Desc", choices=["Asc", "Desc"])
    q.set_defaults(fn=cmd_ls)
    sp.add_parser("shelves", help="list shelves").set_defaults(fn=cmd_shelves)
    q = sp.add_parser("mkshelf", help="create shelf")
    q.add_argument("name")
    q.add_argument("--parent")
    q.set_defaults(fn=cmd_mkshelf)
    q = sp.add_parser("rnshelf", help="rename shelf")
    q.add_argument("shelf")
    q.add_argument("name")
    q.set_defaults(fn=cmd_rnshelf)
    q = sp.add_parser("rmshelf", help="delete shelf (books kept, back to root)")
    q.add_argument("shelf")
    q.set_defaults(fn=cmd_rmshelf)
    q = sp.add_parser("upload", help="upload file(s)")
    q.add_argument("files", nargs="+")
    q.add_argument("--shelf")
    q.set_defaults(fn=cmd_upload)
    q = sp.add_parser("rename", help="rename a book file")
    q.add_argument("book", help="book id (= device path)")
    q.add_argument("name", help="new filename incl. extension")
    q.set_defaults(fn=cmd_rename)
    q = sp.add_parser("mv", help="move books into a shelf (or 'root')")
    q.add_argument("books", nargs="+")
    q.add_argument("--to", required=True)
    q.add_argument("--from", dest="src", help="current shelf (default root)")
    q.set_defaults(fn=cmd_mv)
    q = sp.add_parser("get", help="download a book")
    q.add_argument("book")
    q.add_argument("-o", "--out")
    q.set_defaults(fn=cmd_get)
    q = sp.add_parser("rm", help="DELETE book files from device")
    q.add_argument("books", nargs="+")
    q.add_argument("--from", dest="src")
    q.set_defaults(fn=cmd_rm)
    q = sp.add_parser("apply", help="bulk classify from JSON plan")
    q.add_argument("plan")
    q.add_argument("--from", dest="src")
    q.set_defaults(fn=cmd_apply)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
