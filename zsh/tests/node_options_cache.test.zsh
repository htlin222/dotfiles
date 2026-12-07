#!/usr/bin/env zsh
# Tests for the cached `node --disable-warning` probe in zprofile.symlink.
# Spec: NODE_OPTIONS always has --no-deprecation; it also gets
# --disable-warning=ExperimentalWarning iff the node on PATH accepts that flag.
# The answer may come from a cache, but must be re-probed when node changes.
# Run: zsh zsh/tests/node_options_cache.test.zsh

set -u
SCRIPT_DIR="${0:A:h}"
ZPROFILE="$SCRIPT_DIR/../zprofile.symlink"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/node_cache.XXXXXX")"; TMP="${TMP:A}"  # cache stores resolved paths
trap 'command rm -rf -- "$TMP"' EXIT
CACHE="$TMP/home/.cache/zsh/node_disable_warning"
command mkdir -p "$TMP/home" "$TMP/new" "$TMP/old"

typeset -i pass=0 fail=0
check() {
  if [[ "$3" == "$2" ]]; then print -r -- "  ok   $1"; (( pass++ ))
  else print -r -- "  FAIL $1 -> expected '$2', got '$3'"; (( fail++ )); fi
}

# fake node: "new" accepts the flag, "old" rejects it (like node < 20.11: exit 9);
# each probe is logged so the tests can tell a cache hit from a re-probe
fake_node() {  # fake_node <dir> <exit-code>
  print -r -- "#!/bin/sh
echo probe >> $TMP/probes
exit $2" >| "$1/node"
  chmod +x "$1/node"
}
fake_node "$TMP/new" 0
fake_node "$TMP/old" 9

# Source zprofile in an isolated HOME with only <dir> providing node
nodeopts() {  # nodeopts <dir-or-empty>
  HOME="$TMP/home" PATH="${1:+$1:}/usr/bin:/bin" zsh -f -c \
    "source ${(q)ZPROFILE} >/dev/null 2>&1; print -r -- \$NODE_OPTIONS"
}
probes() { [[ -f $TMP/probes ]] && wc -l < "$TMP/probes" | tr -d ' ' || print 0; }

WITH="--no-deprecation --disable-warning=ExperimentalWarning"
WITHOUT="--no-deprecation"

print "== node options cache =="
check "no node on PATH"                     "$WITHOUT" "$(nodeopts "")"
check "  …and nothing probed"               "0"        "$(probes)"
check "node that accepts the flag"          "$WITH"    "$(nodeopts "$TMP/new")"
check "  …probed once"                      "1"        "$(probes)"
check "  …answer cached"                    "$TMP/new/node 1" "$(<"$CACHE")"
check "second start: same answer"           "$WITH"    "$(nodeopts "$TMP/new")"
check "  …from the cache (no new probe)"    "1"        "$(probes)"
check "different node (old): re-probed"     "$WITHOUT" "$(nodeopts "$TMP/old")"
check "  …probed again"                     "2"        "$(probes)"
check "  …cache now names the old node"     "$TMP/old/node 0" "$(<"$CACHE")"
sleep 1; fake_node "$TMP/old" 0             # same path, node upgraded in place
check "node replaced in place: re-probed"   "$WITH"    "$(nodeopts "$TMP/old")"
check "  …probed again"                     "3"        "$(probes)"
print -r -- "garbage" >| "$CACHE"
check "corrupt cache: re-probed"            "$WITH"    "$(nodeopts "$TMP/old")"
check "  …probed again"                     "4"        "$(probes)"
command rm -rf -- "${CACHE:h}"
check "missing cache dir: re-created"       "$WITH"    "$(nodeopts "$TMP/old")"
check "  …cache written"                    "$TMP/old/node 1" "$(<"$CACHE")"

print ""
print "== summary: ${pass} passed, ${fail} failed =="
(( fail == 0 ))
