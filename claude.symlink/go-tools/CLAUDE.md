# go-tools — Claude Code hook binaries

Go module `github.com/htlin/claude-tools` (Go 1.21). Builds two binaries:

- `claude-hooks` — unified hook runner; `~/.claude/settings.json` wires
  subcommands (`claude-hooks stop`, `claude-hooks user-prompt`, …) to Claude
  Code hook events.
- `claude-statusline` — status bar renderer (tokens, git, CPU/memory).

## Layout

- `cmd/` — main packages (thin dispatchers).
- `internal/hooks/<name>/` — one package per hook subcommand: stop,
  userprompt, posttooluse (format + lint the edited file → additionalContext;
  Bash metrics), fileguard, checkrm, branchguard, delegateedits,
  notification, sessionend, sessionhint, precompact, subagentstop,
  tursosync (spawned internally), depremind, envvalidation,
  checkfileexists (Codex only); plus busy (tmux pane state) and sessiontimer.
- **Shared with Codex CLI** (`~/.codex/config.toml`): check-rm,
  branch-guard, check-file-exists, file-guard (incl. `apply_patch`),
  post-tool-use (Bash only). Output protocol must work for both: allow =
  exit 0 + no stdout; block = `hookSpecificOutput.permissionDecision:"deny"`
  with a non-empty reason (see `internal/protocol/output.go`). No ANSI in
  any JSON hook output (reasons, systemMessage, additionalContext).
- `internal/` support: `config` (paths, embedded formatters.json),
  `protocol` (hook stdin/stdout JSON), `processors` (formatter/linter
  runners), `snapshot` (@LAST context snapshots), `statusline`, `state`,
  `turso` (libSQL sync of prompts.db).
- `pkg/` reusable: `notify` (sox-synthesized beep + ntfy push),
  `groq` (TLDR summaries), `ansi`, `dotenv`, `metrics`,
  `patterns` (risky-command/sensitive-file detection), `context`.

## Portability

Keep hooks OS-neutral: no hardcoded `/tmp` (use `config.TempPath`), system
sound files or `uname`/`date` calls; put unavoidable OS APIs behind build
tags with a no-op fallback. Must compile for macOS, Linux and Windows
(`CGO_ENABLED=0`; Turso sync and IM switching are off without cgo).

## Workflow

```sh
make build      # both binaries, stripped
make install    # build + copy to ~/.local/bin  ← required for changes to take effect
make test       # go test -v ./...
make lint       # golangci-lint || go vet
```

Hooks run from `~/.local/bin`, **not** from this repo — editing Go code does
nothing until `make install`.

## Tests

Table-driven, colocated `*_test.go`. Single package:
`go test -v ./internal/hooks/stop`. Network clients (groq, ntfy,
turso) gate live tests behind `*_LIVE_TEST` env vars — skipped by default.

## Env / secrets

Read via `pkg/dotenv.Get`, lookup order: env var → macOS Keychain
(service `claude-go-tools`, account = key name) → gitignored `.env`
(`op://` refs there are never returned — hooks can't wait for Touch ID).
Keys: `GROQ_API_KEY`, `NTFY_TOPIC`, `TURSO_DATABASE_URL`/`TURSO_AUTH_TOKEN`. Source of truth is
1Password (`Env/env-claude-go-tools`, `Personal/groq`); after rotating,
update the Keychain copy:
`security add-generic-password -U -s claude-go-tools -a <KEY> -w`.
Behavior toggles: `FORCE_DELEGATION`.
Logs land in `~/.claude/logs/*.jsonl` (metrics, events, edits, sessions);
`metrics.AppendJSONL` rotates any log >10MB to `<name>.1`. `prompts.jsonl`
(prompt history) is deliberately never rotated.
