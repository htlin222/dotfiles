---
name: boox-library
description: CRUD the user's BOOX e-reader (Note3) library over LAN via the on-device "BOOX Drop / 傳書" HTTP server — list/search books, create/rename/delete shelves (書架), upload/download/rename/delete books, move books between shelves, and bulk-classify the library from a JSON plan. Use when the user mentions their BOOX, 書庫, 電子書架, 192.168.0.235:8085, or wants to push a book/PDF to the e-reader, organize or 分門別類 their books, or find what's on the device.
---

# BOOX Library

CLI: `python3 ~/.claude/skills/boox-library/scripts/boox.py <cmd>` (stdlib only, JSON output).
Host defaults to `http://192.168.0.235:8085`; override with `BOOX_HOST`.
Precondition: BOOX Drop (傳書) must be open on the device and on the same Wi-Fi. Check with `device`.

| Task                                       | Command                                                                  |
| ------------------------------------------ | ------------------------------------------------------------------------ |
| Connectivity / device info                 | `device`                                                                 |
| List root (shelves + books not on a shelf) | `ls`                                                                     |
| List a shelf                               | `ls --shelf 程式設計`                                                    |
| Search by title                            | `ls -q 血液` (searches whole library)                                    |
| List shelves with counts                   | `shelves`                                                                |
| Create / rename / delete shelf             | `mkshelf 名稱` · `rnshelf 舊 新` · `rmshelf 名稱`                        |
| Upload (optionally straight into a shelf)  | `upload a.pdf b.epub --shelf 醫學・血液腫瘤`                             |
| Download                                   | `get "/storage/emulated/0/Books/x.pdf" -o x.pdf`                         |
| Rename book file                           | `rename "<book id>" "新檔名.pdf"`                                        |
| Move books                                 | `mv "<id>" ... --to <shelf\|root> [--from <shelf>]`                      |
| Delete book FILES                          | `rm "<id>" ... [--from <shelf>]` — irreversible, confirm with user first |
| Bulk classify                              | `apply plan.json` with `{"shelf name": ["<book id>", ...]}`              |

A book's **id is its device path** (`/storage/emulated/0/Books/...`); shelf commands accept name or id.

## Workflow for organizing (分類)

1. `ls --limit 1000` → dump titles/authors/ids; titles can be generic ("A Primer", "Cover"), so look at the filename in `id` too.
2. Draft `{shelf: [ids]}`; verify every book appears exactly once.
3. `apply plan.json` (idempotent: existing shelves reused). Then `shelves` to verify counts.

## Gotchas (verified 2026-10-19 on Note3)

- **Shelves are paginated together with books** (shelves first). Always use a large `--limit`, or shelves get cut off.
- `mv` / `rm` need the books' **current** shelf as `--from` (API keys the selection by source shelf; root = `"null"`). Wrong `--from` returns success but may do nothing — verify after.
- Shelf delete body must be the inner `library` object (the CLI handles this); posting the outer list item returns `success` but deletes nothing. Deleting a shelf keeps its books (they return to root).
- Uploads always land in `/storage/emulated/0/Books/`; shelf membership is metadata only, files never move.
- `DELETE /api/storage/delete` removes the file but leaves a stale library entry; `rm` uses `/api/storage/batDelete`, but a stale entry can still linger until the device rescans.
- Write calls return 200 before the index updates — wait ~1–2 s before re-listing.
- Supported upload formats: azw/azw3/cbz/cbr/chm/djvu/doc(x)/epub/fb2/mobi/odt/pdb/pdf/prc/rtf/txt/html/ppt(x)/xls.
- RTK's curl hook rewrites JSON into a schema summary; use the CLI (urllib) or `rtk proxy curl` for raw responses.

## Raw API (reverse-engineered from the web UI's JS)

All `GET` params go in `?args=<JSON>`.

- `GET /api/library` args `{limit, offset, libraryUniqueId, sortBy, order, query}`
- `GET /api/library/tree` · `POST /api/library` `{parent, name}` · `POST /api/library/rename` `{idString, file, name}` · `POST /api/library/delete` `<library obj>`
- `POST /api/library/upload` multipart `sender`, `parent?`, `file`
- `POST /api/library/move` `{library:{name,idString}, force, map:{selectedMap:{<src|null>:{count:0,selectedAllMode:false,selectedList:[ids]}}}}`
- `POST /api/library/shelf/move` `{<shelfId>: <destShelfId>}` (nest shelves; untested)
- `POST /api/storage/rename` `{idString, file, name}` · `POST /api/storage/batDelete` `{selectedMap:{...}}` · `GET /api/storage/file?args=<path>`
- Also present, unexplored: `/api/note*` (handwritten notes, backup/restore), `/api/media*`, `/api/storage/*` (file manager).
