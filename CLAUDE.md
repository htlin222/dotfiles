# dotfiles — repo guide

Personal macOS/Linux dotfiles. Topic-per-directory layout; anything named
`*.symlink` gets linked into `$HOME` as `.<name>` by `./install.sh link`
(e.g. `zsh/zshrc.symlink → ~/.zshrc`, whole dirs too: `claude.symlink → ~/.claude`).

## Map

| Path                       | What it is                                                                                                                                                                          |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `start/` | What `install.sh` sources (`lib/`) + the Codespaces prebuild script (see its CLAUDE.md) |
| `zsh/`                     | Modular zsh config, lazy plugin loading (see its CLAUDE.md)                                                                                                                         |
| `claude.symlink/`          | `~/.claude` — global CLAUDE.md, `settings.json`, skills, hooks. **Mostly gitignored; only whitelisted paths are tracked** (see `.gitignore` lines 58–67) |
| `claude.symlink/go-tools/` | Go source for `claude-hooks` + `claude-statusline` binaries (see its CLAUDE.md)                                                                                                     |
| `config.symlink/`          | `~/.config` — ~90 app configs (nvim, ghostty, kitty, helix, yazi, …)                                                                                                                |
| `config.symlink/nvim/`     | Live Neovim config: NvChad v2.5 + lazy.nvim                                                                                                                                         |
| `hammerspoon.symlink/`     | Hammerspoon: hyper key, vim mode, window management                                                                                                                                 |
| `tmux/`                    | tmux.conf + TPM plugins (plugins themselves gitignored)                                                                                                                             |
| `git/`                     | gitconfig (delta pager, difftastic on demand, GPG signing), global ignores                                                                                                          |
| `bin/` | `toggle-theme` (light/dark for Ghostty/tmux/Claude), `fix-screens` |
| `shellscripts/`            | ~70 bash utilities, on PATH via zprofile                                                                                                                                            |
| `pyscripts.symlink/`       | ~47 Python utilities (`~/pyscripts`, on PATH)                                                                                                                                       |
| `osx/` | `set-defaults.sh` — macOS `defaults write` settings, run by hand |
| `docs/`                    | Quarto book (`_quarto.yml`), deployed via Netlify                                                                                                                                   |
| `Brewfile` | Full Homebrew bundle (~370 formulae, ~250 casks), only with `install.sh --full`; `Brewfile.core` is the default |

## Conventions

- **Bash 3.2 compatibility** in `install.sh` and `start/` — they run on fresh macOS
  before Homebrew exists. No assoc arrays, no `${var,,}`.
- New shell scripts: run `shellcheck` before committing.
- `claude.symlink/CLAUDE.md` is the **global Claude instructions file**,
  not repo documentation — don't put repo docs there.
- Secrets live in gitignored `.env` files (`**/.env`); `.env.example`
  documents the keys. Never commit credentials (gitleaks runs via husky
  pre-commit).
- Commit style: conventional commits (`feat:`, `fix:`, `chore:` …).

## Common tasks

- Set up or repair a machine: `./install.sh` (the only installer; `check` reports, `link` only relinks)
- Rebuild hooks after Go changes: `./install.sh hooks`
  (builds + copies `claude-hooks`/`claude-statusline` to `~/.local/bin`)
- `dp` (zsh function) — commit + push dotfiles with AI commit message
