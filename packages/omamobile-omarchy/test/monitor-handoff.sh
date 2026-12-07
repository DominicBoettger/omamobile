#!/bin/bash
# SPDX-License-Identifier: MIT
# Run the actual Omarchy helper with a fake Hyprland and no device access.
set -euo pipefail

candidate=$(realpath "${1:?pass the patched monitor-clamshell script}")
original=$(realpath "${2:?pass the stock monitor-clamshell script}")
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
export HOME=$t/home
export CALLS=$t/calls
mkdir -p "$HOME/.config/hypr" "$t/bin"
export PATH="$t/bin:$PATH"

cat >"$t/bin/hyprctl" <<'STUB'
#!/bin/bash
case $1 in
  monitors)
    printf '[{"name":"%s","disabled":%s,"scale":%s}]\n' "$CONNECTOR" "$DISABLED" "$SCALE"
    ;;
  eval|dispatch)
    printf '%s\n' "$*" >>"$CALLS"
    ;;
  *) exit 99 ;;
esac
STUB
printf '#!/bin/bash\nprintf "%%s\\n" "$CONNECTOR"\n' >"$t/bin/omarchy-hyprland-monitor-laptop"
for helper in hw-clamshell hw-external-monitors hyprland-monitor-external-active \
              hyprland-monitor-internal hyprland-monitor-internal-mirror restart-hyprctl; do
  printf '#!/bin/bash\nexit 1\n' >"$t/bin/omarchy-$helper"
done
chmod +x "$t/bin/"*

config=$HOME/.config/hypr/monitors.lua
cat >"$config" <<'LUA'
local omarchy_monitor_scale = 3
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })
LUA
config_hash=$(sha256sum "$config")

check() {
  local script=$1 handoff=$2 connector=$3 disabled=$4 scale=$5 expected=$6
  : >"$CALLS"
  OMAMOBILE_MONITOR_HANDOFF="$handoff" CONNECTOR="$connector" DISABLED="$disabled" SCALE="$scale" \
    bash "$script"
  if [[ $expected == preserved ]]; then
    [[ ! -s $CALLS ]]
  else
    grep -F "output = \"$connector\"" "$CALLS" | grep -F 'mode = "preferred"' >/dev/null
  fi
  [[ $(sha256sum "$config") == "$config_hash" ]]
}

check "$original"  1 DSI-1 false 2.4 rewritten
check "$candidate" 1 DSI-1 false 2.4 preserved
check "$candidate" 1 DSI-2 false 2.0 preserved
check "$candidate" 1 DSI-1 true  2.4 preserved
check "$candidate" 1 DSI-1 false null preserved
check "$candidate" 0 DSI-1 true  2.4 rewritten
check "$candidate" 0 DSI-1 false 2.4 rewritten
check "$candidate" 1 eDP-1 false 2.4 rewritten
check "$candidate" 1 DSI-3 false 2.4 rewritten

# A personal panel rule is also left in the compositor's hands.
printf 'hl.monitor({ output = "DSI-1", mode = "1080x2364@60", position = "0x0", scale = 2.4 })\n' >>"$config"
config_hash=$(sha256sum "$config")
check "$candidate" 1 DSI-1 false 2.6 preserved
check "$candidate" 0 DSI-1 false 2.6 rewritten

echo 'ok - Rango handoff retains active rules, with stock recovery for non-handoff outputs intact'
