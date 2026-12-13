#!/bin/bash
# SPDX-License-Identifier: MIT
# Unit tests for bin/omarchy-dictation-earwig using a fake earwig binary.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
tool="$here/../bin/omarchy-dictation-earwig"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/bin"
cat > "$tmp/bin/earwig" <<'EOF'
#!/usr/bin/env python3
import os, sys

state = os.environ.get("FAKE_EARWIG_STATE", "idle")
latched = os.environ.get("FAKE_EARWIG_LATCHED", "true").lower() == "true"
log = os.environ["FAKE_EARWIG_LOG"]
cmd = sys.argv[1] if len(sys.argv) > 1 else ""

if cmd == "status":
    if state == "stopped":
        sys.exit(1)
    import json
    print(json.dumps({"state": {"state": state, "latched": latched}}))
    sys.exit(0)

with open(log, "a") as fh:
    fh.write(cmd + "\n")
EOF
chmod +x "$tmp/bin/earwig"

export PATH="$tmp/bin:$PATH"
export FAKE_EARWIG_LOG="$tmp/calls.log"
failures=0

check() {
  local name=$1; shift
  if "$@"; then
    echo "ok - $name"
  else
    echo "not ok - $name" >&2
    failures=$((failures + 1))
  fi
}

: > "$FAKE_EARWIG_LOG"
FAKE_EARWIG_STATE=idle "$tool" start
check "start when idle triggers toggle" grep -qx "toggle" "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
FAKE_EARWIG_STATE=recording "$tool" start
check "start when already recording is a no-op" test ! -s "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
! FAKE_EARWIG_STATE=finalizing "$tool" start 2>/dev/null
check "start when finalizing fails cleanly" test ! -s "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
FAKE_EARWIG_STATE=recording FAKE_EARWIG_LATCHED=true "$tool" stop
check "stop when latched recording triggers toggle" grep -qx "toggle" "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
FAKE_EARWIG_STATE=recording FAKE_EARWIG_LATCHED=false "$tool" stop
check "stop when held recording triggers release" grep -qx "release" "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
FAKE_EARWIG_STATE=idle "$tool" stop
FAKE_EARWIG_STATE=stopped "$tool" stop
check "stop when idle or stopped exits 0 with no calls" test ! -s "$FAKE_EARWIG_LOG"

: > "$FAKE_EARWIG_LOG"
"$tool" toggle
"$tool" cancel
check "toggle and cancel delegate cleanly" test "$(tr '\n' ' ' < "$FAKE_EARWIG_LOG")" = "toggle cancel "

rc=0
"$tool" bogus >/dev/null 2>&1 || rc=$?
check "invalid arg exits non-zero" test "$rc" -ne 0

exit $((failures > 0))
