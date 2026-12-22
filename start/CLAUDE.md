# start/ — installer support

`/install.sh` is the only entry point; this folder holds what it sources.

- `lib/ui.sh` — terminal output: `ui_step`, `ui_ok/info/warn`, `ui_fail`
  (aborts), `ui_run LABEL CMD…` (spinner, shows output on failure).
- `lib/links.sh` — `link_file SRC DST`; conflicts are moved to `*.backup`.
- `codespace_prewarm.sh` — runs in Codespaces prebuilds. Other repos fetch it
  by URL, so don't move or rename it. Keep its apt list in step with
  `APT_PACKAGES` in `install.sh`.

## Constraints

- Bash 3.2: no associative arrays, `${var,,}` or `readarray`.
- Never prompt, except for the OS's own password prompts; don't put those
  commands behind the spinner.
- Verify with `shellcheck --severity=warning install.sh start/lib/*.sh` and
  `HOME=$(mktemp -d) ./install.sh link` from a scratch clone.
