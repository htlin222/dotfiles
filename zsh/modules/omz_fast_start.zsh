# omz_fast_start.zsh — make oh-my-zsh's startup cheaper WITHOUT changing what it does.
#
# Usage (zshrc):   _omz_fast_begin; source "$ZSH/oh-my-zsh.sh"; _omz_fast_end
#
# oh-my-zsh and its plugins shell out on EVERY start for values that only
# change when a binary, the OS or the machine name changes:
#   scutil --get ComputerName   (oh-my-zsh.sh: SHORT_HOST)
#   git rev-parse HEAD          (oh-my-zsh.sh: zcompdump revision, run in $ZSH)
#   git version                 (plugins/git)
#   uname -a                    (fast-syntax-highlighting)
#   mkdir -p <existing dir>     (oh-my-zsh.sh: cache dir)
# and runs `compinit` without -C, re-globbing every $fpath dir.
#
# Between _omz_fast_begin and _omz_fast_end, thin wrappers answer exactly those
# calls without forking; every other call, cache miss or failure goes to the
# real command. _omz_fast_end removes every wrapper (and itself), so nothing
# leaks into the interactive shell. Tests: zsh/tests/omz_fast_start.test.zsh

# _omz_memo <cache-name> <depends-on-file> <cmd...>
# Print the cached stdout of <cmd> if the cache is strictly newer than
# <depends-on-file>; otherwise run <cmd>, cache its stdout on success, print it.
# (Callers use $(...), which drops trailing newlines either way.)
_omz_memo() {
  local cache="${ZSH_CACHE_DIR:-$HOME/.cache/zsh}/omz-memo/$1" dep="$2" out
  shift 2
  if [[ -f "$cache" && -e "$dep" && "$cache" -nt "$dep" ]]; then
    print -r -- "$(<"$cache")"
    return 0
  fi
  out="$("$@")" || return
  [[ -d "${cache:h}" ]] || command mkdir -p "${cache:h}"
  print -r -- "$out" >| "$cache"
  print -r -- "$out"
}

# compinit wrapper. OMZ runs `compinit -u -d <dump>`, which globs every $fpath
# dir to count completion files and rebuilds the dump only if the count
# changed. A stamp records when that full check last ran; if every $fpath dir
# is strictly older than the stamp, no completion file was added or removed
# since, so the check is guaranteed to pass and -C loads the very same dump.
# Any changed dir (or no stamp/dump) → the normal full check, then re-stamp.
# Replaces itself with the real (autoloaded) compinit on first call.
_omz_fast_compinit() {
  unfunction compinit
  autoload -Uz compinit
  local dump="" stamp i d
  for (( i = 1; i < $#; i++ )); do
    [[ "${@[i]}" == -d ]] && dump="${@[i+1]}"
  done
  if [[ -n "$dump" && -s "$dump" ]]; then
    stamp="$dump.fpath-checked"
    if [[ -f "$stamp" ]]; then
      for d in $fpath; do
        [[ -d "$d" && ! "$stamp" -nt "$d" ]] && { stamp=""; break; }
      done
      [[ -n "$stamp" ]] && { compinit -C "$@"; return; }
      stamp="$dump.fpath-checked"
    fi
    compinit "$@" && : >| "$stamp"
  else
    compinit "$@"
  fi
}

_omz_fast_begin() {
  typeset -ga _omz_fast_shims=()

  if (( ! $+functions[scutil] )); then
    _omz_fast_shims+=(scutil)
    function scutil {
      if [[ "$*" == "--get ComputerName" ]]; then
        _omz_memo computername /Library/Preferences/SystemConfiguration/preferences.plist \
          command scutil "$@"
      else
        command scutil "$@"
      fi
    }
  fi

  if (( ! $+functions[uname] )); then
    _omz_fast_shims+=(uname)
    function uname {  # -a includes the nodename, so the cache is per $HOST
      if [[ "$*" == "-a" ]]; then
        _omz_memo "uname-a-$HOST" /System/Library/CoreServices/SystemVersion.plist \
          command uname "$@"
      else
        command uname "$@"
      fi
    }
  fi

  if (( ! $+functions[mkdir] )); then
    _omz_fast_shims+=(mkdir)
    function mkdir {  # `mkdir -p <existing dir>` is a no-op
      [[ $# == 2 && "$1" == -p && -d "$2" ]] && return 0
      command mkdir "$@"
    }
  fi

  if (( ! $+functions[git] )); then
    _omz_fast_shims+=(git)
    function git {
      local bin head
      if [[ "$*" == "version" ]] && bin="$(whence -p git)"; then
        _omz_memo git-version "${bin:A}" command git "$@"
      elif [[ "$*" == "rev-parse HEAD" && "$PWD" == "$ZSH" && -d .git && -f .git/HEAD ]]; then
        # The answer git would give, read straight from HEAD / the loose ref;
        # anything else (packed ref, odd HEAD) asks git itself.
        head="$(<.git/HEAD)"
        if [[ "$head" == "ref: "* && -f ".git/${head#ref: }" ]]; then
          print -r -- "$(<".git/${head#ref: }")"
        elif [[ ${#head} == 40 && "$head" != *[^0-9a-f]* ]]; then
          print -r -- "$head"
        else
          command git "$@"
        fi
      else
        command git "$@"
      fi
    }
  fi

  # Only wrap compinit if it is still the plain autoload stub (not yet loaded)
  if [[ "${functions[compinit]}" == *"builtin autoload -X"* ]] || (( ! $+functions[compinit] )); then
    functions[compinit]="${functions[_omz_fast_compinit]}"
  fi
}

_omz_fast_end() {
  (( ${#_omz_fast_shims} )) && unfunction $_omz_fast_shims
  # If OMZ never called compinit, put the plain autoload stub back
  if [[ "${functions[compinit]}" == "${functions[_omz_fast_compinit]}" ]]; then
    unfunction compinit
    autoload -Uz compinit
  fi
  unset _omz_fast_shims
  unfunction _omz_memo _omz_fast_compinit _omz_fast_begin _omz_fast_end
}
