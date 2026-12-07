#!/usr/bin/env zsh
# Tests for modules/omz_fast_start.zsh: every wrapper must give the answer the
# real command gives, caches must refresh when their source changes, and
# nothing may be left behind after _omz_fast_end.
# Run: zsh zsh/tests/omz_fast_start.test.zsh

set -u
SCRIPT_DIR="${0:A:h}"
MODULE="$SCRIPT_DIR/../modules/omz_fast_start.zsh"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/omz_fast_start.XXXXXX")"
trap 'command rm -rf -- "$TMP"' EXIT

typeset -i pass=0 fail=0
ok()   { print -r -- "  ok   $1"; (( pass++ )); }
bad()  { print -r -- "  FAIL $1"; (( fail++ )); }
check() {  # check <desc> <expected> <got>
  if [[ "$3" == "$2" ]]; then ok "$1"; else bad "$1 -> expected '$2', got '$3'"; fi
}

# Run a snippet in a clean zsh with the module loaded and isolated caches
run() {
  ZSH_CACHE_DIR="$TMP/cache" zsh -f -c "source ${(q)MODULE}; $1" 2>&1
}

print "== _omz_memo =="
counter="$TMP/counter"; : >| "$counter"; dep="$TMP/dep"; : >| "$dep"
sleep 1  # cache file must be strictly newer than dep
tick='print -n x >> '"${(q)counter}"'; print -r -- "v$(wc -c < '"${(q)counter}"' | tr -d " ")"'
check "miss runs the command"         "v1" "$(run "_omz_memo t ${(q)dep} zsh -fc ${(q)tick}")"
check "hit returns the cached value"  "v1" "$(run "_omz_memo t ${(q)dep} zsh -fc ${(q)tick}")"
check "hit did not run the command"   "1"  "$(wc -c < "$counter" | tr -d ' ')"
sleep 1; : >| "$dep"
check "newer dependency refreshes"    "v2" "$(run "_omz_memo t ${(q)dep} zsh -fc ${(q)tick}")"
run "_omz_memo failing ${(q)dep} false" >/dev/null
check "failing command: non-zero"     "1"  "$(run "_omz_memo failing ${(q)dep} false; print \$?")"
check "failing command: not cached"   "no" "$([[ -e $TMP/cache/omz-memo/failing ]] && print yes || print no)"
check "missing dependency: no hit"    "v3" "$(run "_omz_memo t $TMP/nonexistent zsh -fc ${(q)tick}")"

print "== wrappers give the real answer =="
repo="$TMP/repo"
command git init -q "$repo"
command git -C "$repo" -c user.email=t@t -c user.name=t commit -q --allow-empty -m one
real_head="$(command git -C "$repo" rev-parse HEAD)"
in_omz() { run "ZSH=${(q)repo}; _omz_fast_begin; builtin cd -q ${(q)repo}; $1"; }
check "git rev-parse HEAD (loose ref)"   "$real_head" "$(in_omz 'git rev-parse HEAD')"
command git -C "$repo" pack-refs --all
check "git rev-parse HEAD (packed ref)"  "$real_head" "$(in_omz 'git rev-parse HEAD')"
command git -C "$repo" checkout -q --detach
check "git rev-parse HEAD (detached)"    "$real_head" "$(in_omz 'git rev-parse HEAD')"
other="$TMP/other"; command git init -q "$other"
command git -C "$other" -c user.email=t@t -c user.name=t commit -q --allow-empty -m two
check "git outside \$ZSH is passed through" "$(command git -C "$other" rev-parse HEAD)" \
  "$(run "ZSH=${(q)repo}; _omz_fast_begin; builtin cd -q ${(q)other}; git rev-parse HEAD")"
check "git version"            "$(command git version)" "$(run '_omz_fast_begin; git version')"
check "git version (cached)"   "$(command git version)" "$(run '_omz_fast_begin; git version')"
check "uname -a"               "$(command uname -a)"    "$(run '_omz_fast_begin; uname -a')"
check "uname -s passed through" "$(command uname -s)"   "$(run '_omz_fast_begin; uname -s')"
if [[ "$OSTYPE" == darwin* ]]; then
  check "scutil --get ComputerName" "$(command scutil --get ComputerName)" \
    "$(run '_omz_fast_begin; scutil --get ComputerName')"
fi
check "mkdir -p existing dir"  "0"   "$(run "_omz_fast_begin; mkdir -p ${(q)TMP}; print \$?")"
check "mkdir -p new dir"       "yes" "$(run "_omz_fast_begin; mkdir -p ${(q)TMP}/a/b && [[ -d ${(q)TMP}/a/b ]] && print yes")"
check "mkdir (no -p)"          "yes" "$(run "_omz_fast_begin; mkdir ${(q)TMP}/c && [[ -d ${(q)TMP}/c ]] && print yes")"

print "== nothing leaks, nothing is overridden =="
check "_omz_fast_end removes every helper" "" \
  "$(run 'autoload -Uz compinit; _omz_fast_begin; _omz_fast_end; for f in git uname scutil mkdir _omz_memo _omz_fast_compinit _omz_fast_begin _omz_fast_end; (( $+functions[$f] )) && print -n "$f "')"
check "compinit back to its autoload stub" \
  "$(zsh -fc 'autoload -Uz compinit; print -r -- ${functions[compinit]}')" \
  "$(run 'autoload -Uz compinit; _omz_fast_begin; _omz_fast_end; print -r -- ${functions[compinit]}')"
check "a user's own git function is kept" "mine" \
  "$(run 'git() { print mine; }; _omz_fast_begin; _omz_fast_end; git version')"

print "== compinit wrapper behaves exactly like plain compinit =="
# Differential: two identical completion dirs; one shell runs plain compinit,
# the other goes through the wrapper. After every change both must agree.
for side in plain fast; do command mkdir -p "$TMP/$side/comp"; done
both() { local side; for side in plain fast; do eval "${1//@/$TMP/$side}"; done; }
probe() {  # probe <side> <cmd>: fresh login-like shell, print the completion
  local setup="fpath=(${(q)TMP}/$1/comp \$fpath); autoload -Uz compinit"
  if [[ $1 == fast ]]; then
    run "$setup; _omz_fast_begin; compinit -u -d ${(q)TMP}/$1/dump; _omz_fast_end; print -r -- \${_comps[$2]:-none}"
  else
    run "$setup; compinit -u -d ${(q)TMP}/$1/dump; print -r -- \${_comps[$2]:-none}"
  fi
}
same() {  # same <desc> <cmd>
  local want="$(probe plain $2)" got="$(probe fast $2)"
  check "$1 ($2: $want)" "$want" "$got"
}
both 'print -r -- "#compdef foo" >| @/comp/_foo'
same "1st start, no dump yet"           foo
same "2nd start, dump but no stamp"     foo
check "stamp file written" "yes" "$([[ -f $TMP/fast/dump.fpath-checked ]] && print yes)"
same "3rd start, -C path"               foo
sleep 1
both 'print -r -- "#compdef baz" >| @/comp/_baz'
same "completion file added"            baz
same "next start after the add"         baz
both 'command rm -f @/comp/_baz'
same "completion file removed"          baz
sleep 1
both 'print -r -- "#compdef qux" >| @/comp/_qux'
same "added again after a removal"      qux
same "unrelated command untouched"      foo

print ""
print "== summary: ${pass} passed, ${fail} failed =="
(( fail == 0 ))
