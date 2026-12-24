#!/usr/bin/env bash
#
# install.sh — the only installer. Same command on macOS and Linux, safe to
# re-run, never asks questions (existing files are moved to *.backup).
#
# Must stay at the repo root: GitHub Codespaces only auto-runs it from here.
# Bash 3.2 compatible — runs on fresh macOS before Homebrew exists.

set -e

cd "$(dirname "$0")"
DOTFILES_ROOT=$(pwd -P)

source "$DOTFILES_ROOT/start/lib/ui.sh"
source "$DOTFILES_ROOT/start/lib/links.sh"

usage() {
  cat <<'EOF'
Usage: ./install.sh [step…] [--full]

With no step, runs all of them in order:

  packages   Homebrew + Brewfile.core (macOS) or apt packages (Linux)
  shell      oh-my-zsh, zsh plugins, tmux plugin manager, login shell
  link       symlink the dotfiles into $HOME
  hooks      build the Claude Code hooks (macOS)

  check      only report what is missing; changes nothing

  --full     install the full Brewfile instead of Brewfile.core
EOF
}

OS=$(uname -s)
FULL=false
STEPS=''

for arg in "$@"; do
  case "$arg" in
    packages | shell | link | hooks | check) STEPS="$STEPS $arg" ;;
    --full) FULL=true ;;
    -h | --help) usage; exit 0 ;;
    *) usage >&2; ui_fail "unknown argument: $arg" ;;
  esac
done
STEPS=${STEPS:-packages shell link hooks}

case "$OS" in
  Darwin | Linux) ;;
  *) ui_fail "unsupported OS: $OS" ;;
esac

have() { command -v "$1" >/dev/null 2>&1; }

# as_root CMD… — run with sudo unless already root.
as_root() { if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi; }

load_brew() { # put an installed Homebrew on PATH (a fresh install isn't)
  local b
  have brew && return 0
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [ -x "$b" ] && eval "$("$b" shellenv)" && return 0
  done
  return 1
}

# ------------------------------------------------------------- packages
APT_PACKAGES="zsh tmux neovim git curl wget ripgrep fd-find fzf bat eza zoxide
  build-essential unzip fontconfig sox"

step_packages() {
  ui_step "Packages"
  if [ "$OS" = Darwin ]; then
    if ! load_brew; then
      ui_info "installing Homebrew (may ask for your password)…"
      NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
      load_brew || ui_fail "Homebrew was installed but not found"
    fi
    local file=Brewfile.core
    $FULL && file=Brewfile
    # Streamed, not spinnered: long, and casks may ask for a password.
    if brew bundle --file="$DOTFILES_ROOT/$file"; then
      ui_ok "$file installed"
    else
      ui_warn "some packages in $file failed — see above; continuing"
    fi
    return 0
  fi

  if ! have apt-get; then
    ui_warn "no apt on this system — install these yourself: $(echo $APT_PACKAGES)"
    return 0
  fi
  local pkg missing=''
  as_root apt-get update -qq || ui_warn "apt-get update failed; continuing"
  # One at a time, so a package this release lacks doesn't stop the rest.
  for pkg in $APT_PACKAGES; do
    dpkg -s "$pkg" >/dev/null 2>&1 && continue
    # confold: keep an existing config file instead of stopping to ask.
    as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
      -o Dpkg::Options::=--force-confold "$pkg" >/dev/null || missing="$missing $pkg"
  done
  if [ -n "$missing" ]; then ui_warn "could not install:$missing"; else ui_ok "apt packages installed"; fi

  # Debian/Ubuntu rename these two.
  mkdir -p "$HOME/.local/bin"
  if have fdfind && ! have fd; then ln -sf "$(command -v fdfind)" "$HOME/.local/bin/fd"; fi
  if have batcat && ! have bat; then ln -sf "$(command -v batcat)" "$HOME/.local/bin/bat"; fi
  if ! have atuin; then
    ui_run "atuin" sh -c 'curl --proto "=https" --tlsv1.2 -LsSf https://setup.atuin.sh | sh' || true
  fi
}

# ---------------------------------------------------------------- shell
ZSH_ADDONS='themes/powerlevel10k|https://github.com/romkatv/powerlevel10k
plugins/zsh-autosuggestions|https://github.com/zsh-users/zsh-autosuggestions
plugins/fast-syntax-highlighting|https://github.com/zdharma-continuum/fast-syntax-highlighting
plugins/zsh-vi-mode|https://github.com/jeffreytse/zsh-vi-mode
plugins/fzf-tab|https://github.com/Aloxaf/fzf-tab
plugins/zsh-autopair|https://github.com/hlissner/zsh-autopair
plugins/zsh-lazyload|https://github.com/qoomon/zsh-lazyload
plugins/zsh-defer|https://github.com/romkatv/zsh-defer
plugins/zsh-auto-notify|https://github.com/MichaelAquilina/zsh-auto-notify'

clone_once() { # url dst
  if [ -d "$2" ]; then return 0; fi
  ui_run "$(basename "$2")" git clone --depth=1 "$1" "$2" || true
}

step_shell() {
  ui_step "Shell"
  if [ ! -d "$HOME/.oh-my-zsh" ]; then
    ui_run "oh-my-zsh" git clone --depth=1 https://github.com/ohmyzsh/ohmyzsh "$HOME/.oh-my-zsh"
  fi
  local entry
  for entry in $ZSH_ADDONS; do
    clone_once "${entry##*|}" "$HOME/.oh-my-zsh/custom/${entry%%|*}"
  done
  clone_once https://github.com/tmux-plugins/tpm "$HOME/.tmux/plugins/tpm"
  ui_ok "zsh and tmux plugins ready"
  set_login_shell
}

set_login_shell() {
  local zsh_path current
  zsh_path=$(command -v zsh) || { ui_warn "zsh not found; login shell unchanged"; return 0; }
  if [ "$OS" = Darwin ]; then
    current=$(dscl . -read "/Users/$(id -un)" UserShell 2>/dev/null | awk '{print $2}')
  else
    current=$(getent passwd "$(id -un)" | cut -d: -f7)
  fi
  case "$current" in */zsh) return 0 ;; esac
  if [ "$(id -u)" -eq 0 ] || sudo -n true 2>/dev/null; then
    as_root chsh -s "$zsh_path" "$(id -un)" && ui_ok "login shell set to zsh" && return 0
  elif [ -t 0 ]; then
    chsh -s "$zsh_path" && ui_ok "login shell set to zsh" && return 0
  fi
  ui_warn "login shell unchanged — run: chsh -s $zsh_path"
}

# ----------------------------------------------------------------- link
# Linux boxes get the terminal essentials only; ~/.config and ~/.claude stay
# real directories there because other tools keep state in them.
LINUX_LINKS='zsh/zshrc.symlink|.zshrc
zsh/zprofile.symlink|.zprofile
zsh/zshenv.symlink|.zshenv
zsh/p10k.zsh.symlink|.p10k.zsh
tmux/tmux.conf.symlink|.tmux.conf
git/gitconfig.symlink|.gitconfig
git/gitignore_global.symlink|.gitignore_global
config.symlink/nvim|.config/nvim'

list_links() { # print "repo path|path under $HOME", one per line
  local src
  if [ "$OS" = Darwin ]; then
    for src in *.symlink */*.symlink; do
      printf '%s|.%s\n' "$src" "$(basename "$src" .symlink)"
    done
    echo 'git/gitconfig-credential-macos|.gitconfig-credential'
  else
    printf '%s\n' "$LINUX_LINKS"
    echo 'git/gitconfig-credential-linux|.gitconfig-credential'
  fi
}

step_link() {
  ui_step "Links"
  # The zsh config loads its modules through ~/.dotfiles.
  if [ ! "$HOME/.dotfiles" -ef "$DOTFILES_ROOT" ]; then
    if [ -e "$HOME/.dotfiles" ] && [ ! -L "$HOME/.dotfiles" ]; then
      ui_fail "$HOME/.dotfiles is a different copy — run its install.sh instead"
    fi
    link_file "$DOTFILES_ROOT" "$HOME/.dotfiles"
  fi
  local line
  while IFS= read -r line; do
    link_file "$DOTFILES_ROOT/${line%%|*}" "$HOME/${line##*|}"
  done < <(list_links)
  links_summary
}

# ---------------------------------------------------------------- hooks
step_hooks() {
  # Build wherever ~/.claude is this repo's claude.symlink: always on macOS,
  # and on a Linux machine that links it by hand.
  [ "$OS" = Darwin ] || [ "$HOME/.claude" -ef "$DOTFILES_ROOT/claude.symlink" ] || return 0
  ui_step "Claude hooks"
  if ! have go; then
    ui_warn "go not found — run: ./install.sh packages hooks"
  elif ! ui_run "build and install to ~/.local/bin" make -C "$DOTFILES_ROOT/claude.symlink/go-tools" install; then
    ui_warn "Claude hooks were not updated"
  fi
}

# ---------------------------------------------------------------- check
step_check() {
  ui_step "Check"
  local bad=0 line cmd
  while IFS= read -r line; do
    if [ ! "$HOME/${line##*|}" -ef "$DOTFILES_ROOT/${line%%|*}" ]; then
      ui_warn "not linked: ~/${line##*|}"
      bad=$((bad + 1))
    fi
  done < <(list_links)
  for cmd in zsh tmux nvim git rg fd fzf bat eza zoxide sox; do
    have "$cmd" || { ui_warn "missing command: $cmd"; bad=$((bad + 1)); }
  done
  if [ "$OS" = Darwin ]; then
    for cmd in brew go gitleaks claude-hooks claude-statusline; do
      have "$cmd" || { ui_warn "missing command: $cmd"; bad=$((bad + 1)); }
    done
  fi
  [ -d "$HOME/.oh-my-zsh" ] || { ui_warn "missing: ~/.oh-my-zsh"; bad=$((bad + 1)); }
  if [ "$bad" -gt 0 ]; then ui_fail "$bad problem(s) — ./install.sh fixes most of them"; fi
  ui_ok "everything is in place"
}

# ----------------------------------------------------------------- main
ui_banner "dotfiles" "$DOTFILES_ROOT"
load_brew || true
export PATH="$HOME/.local/bin:$PATH"
for step in $STEPS; do "step_$step"; done
ui_done "Done"
case " $STEPS " in
  *" shell "*) echo "  Next: open a new terminal. In tmux, press prefix + I once to install its plugins." ;;
esac
