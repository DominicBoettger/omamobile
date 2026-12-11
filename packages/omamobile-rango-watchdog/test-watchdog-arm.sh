#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline test of payload/rango-watchdog-arm: fake sysfs/dev trees, fake busctl.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); S=$here/payload/rango-watchdog-arm
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; pass=0 fail=0
mkbus() {  # $1: mode ok|setfail|wrong
  cat > "$t/busctl" <<B
#!/bin/bash
echo "\$*" >> "$t/bus.log"
case "\$1:$1" in
  set-property:setfail) exit 1 ;;
  set-property:*) echo "\${@: -1}" > "$t/val" ;;
  get-property:wrong) echo "t 0" ;;
  get-property:*) echo "t \$(cat "$t/val")" ;;
esac
B
  chmod +x "$t/busctl"; : > "$t/bus.log"; rm -f "$t/val"
}
mk() {  # $1 root, $2 device name, $3 options ('' = no file), $4 chardev yes|no
  local r=$1; rm -rf "$r"; mkdir -p "$r/sys/devices/platform/$2" "$r/sys/class/watchdog/watchdog1" "$r/dev"
  ln -s "../../../devices/platform/$2" "$r/sys/class/watchdog/watchdog1/device"
  [[ -n $3 ]] && echo "$3" > "$r/sys/class/watchdog/watchdog1/options"
  [[ $4 == yes ]] && mknod "$r/dev/watchdog1" c 1 3 2>/dev/null || { [[ $4 == yes ]] && touch "$r/dev/watchdog1.fake"; }
  return 0
}
check() {  # name, expected line regex, expected rc, expect set-property 0|1
  local out rc sets
  out=$(ROOT=$t/r BUSCTL=$t/busctl bash "$S" 2>&1); rc=$?
  sets=$(grep -c '^set-property' "$t/bus.log")
  if [[ $out =~ $2 && $rc == "$3" && $sets == "$4" ]]; then echo "ok - $1"; pass=$((pass+1))
  else echo "FAIL - $1: rc=$rc sets=$sets out=[$out]"; fail=$((fail+1)); fi
}
# A char device needs root; without it the script's -c check fails. Run the
# "armed" cases only where mknod works, else check they skip on /dev.
canmk=no; mknod "$t/probe" c 1 3 2>/dev/null && canmk=yes; rm -f "$t/probe"
mkbus ok; mk "$t/r" 200c5000.watchdog 0x180 yes
check "running kernel (0x180): skipped, no D-Bus call" '^WATCHDOG_ARM=skipped no keepalive \(options 0x180\)$' 0 0
mkbus ok; mk "$t/r" 200c4000.watchdog 0x8180 yes
check "watchdog1 is cl0: skipped" '^WATCHDOG_ARM=skipped watchdog1 is 200c4000.watchdog, not 200c5000$' 0 0
mkbus ok; mk "$t/r" 200c5000.watchdog '' yes
check "no options file: skipped" '^WATCHDOG_ARM=skipped no options$' 0 0
mkbus ok; mk "$t/r" 200c5000.watchdog 'junk' yes
check "malformed options: skipped" "^WATCHDOG_ARM=skipped options 'junk'$" 0 0
mkbus ok; rm -rf "$t/r"; mkdir -p "$t/r"
check "no watchdog1: skipped" '^WATCHDOG_ARM=skipped no watchdog1$' 0 0
if [[ $canmk == yes ]]; then
  mkbus ok; mk "$t/r" 200c5000.watchdog 0x8180 yes
  check "fixed kernel (0x8180): armed, 30 s" '^WATCHDOG_ARM=armed watchdog1 200c5000 options=0x8180 runtime=30000000us$' 0 1
  grep -q 'RuntimeWatchdogUSec t 30000000$' "$t/bus.log" && echo "ok - set-property value" && pass=$((pass+1)) || { echo "FAIL - set-property value"; fail=$((fail+1)); }
  mkbus setfail; mk "$t/r" 200c5000.watchdog 0x8180 yes
  check "set-property fails: failed rc 1" '^WATCHDOG_ARM=failed set-property$' 1 1
  mkbus wrong; mk "$t/r" 200c5000.watchdog 0x8180 yes
  check "read back differs: failed rc 1" "^WATCHDOG_ARM=failed read back 't 0'$" 1 1
else
  mkbus ok; mk "$t/r" 200c5000.watchdog 0x8180 no
  check "fixed kernel, no char device (no root here): skipped" '^WATCHDOG_ARM=skipped no /dev/watchdog1$' 0 0
fi
mkbus ok; mk "$t/r" 200c5000.watchdog 0x8180 no
check "no /dev/watchdog1: skipped" '^WATCHDOG_ARM=skipped no /dev/watchdog1$' 0 0
echo "RESULT pass=$pass fail=$fail"; [[ $fail == 0 ]]
