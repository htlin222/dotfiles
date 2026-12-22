#!/usr/bin/env bash
#
# links.sh — symlink helper for install.sh.
# Requires ui.sh to be sourced first, and $DOTFILES_ROOT to be set.

LINKED=0
ALREADY=0
BACKED_UP=0

ui_home() { # abbreviate $HOME to ~ for display
  case "$1" in
    "$HOME"/*) printf '~%s' "${1#"$HOME"}" ;;
    *) printf '%s' "$1" ;;
  esac
}

# link_file SRC DST — link DST → SRC. Whatever is already there is moved to
# DST.backup, except stale links into this repo, which are simply replaced.
link_file() {
  local src=$1 dst=$2 backup

  # Same file already (also guards against linking the repo onto itself).
  if [ "$dst" -ef "$src" ]; then
    ALREADY=$((ALREADY + 1))
    return 0
  fi

  if [ -L "$dst" ] && [ ! -e "$dst" ]; then
    case "$(readlink "$dst")" in
      "$DOTFILES_ROOT"/* | "$HOME"/.dotfiles/*) rm "$dst" ;;
    esac
  fi

  if [ -e "$dst" ] || [ -L "$dst" ]; then
    backup="$dst.backup"
    # Never overwrite an earlier backup.
    if [ -e "$backup" ] || [ -L "$backup" ]; then backup="$backup.$(date +%Y%m%d%H%M%S)"; fi
    mv "$dst" "$backup"
    BACKED_UP=$((BACKED_UP + 1))
    ui_warn "backed up $(ui_home "$dst") ${C_DIM}→ $(ui_home "$backup")${C_RESET}"
  fi

  mkdir -p "$(dirname "$dst")"
  ln -s "$src" "$dst"
  LINKED=$((LINKED + 1))
  ui_ok "$(ui_home "$dst") ${C_DIM}→ ${src#"$DOTFILES_ROOT"/}${C_RESET}"
}

links_summary() {
  ui_info "$LINKED linked $I_DOT $ALREADY already linked $I_DOT $BACKED_UP backed up"
}
