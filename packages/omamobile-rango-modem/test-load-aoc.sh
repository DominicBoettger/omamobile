#!/bin/bash
# SPDX-License-Identifier: MIT
# Tests for payload/load-aoc against a fake root with stub modprobe and
# insmod; the pinned digests are replaced by those of the fake files.
# Run: bash test-load-aoc.sh
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
FAILS=0 DIRS=() BOOT=0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0
trap 'for d in "${DIRS[@]}"; do rm -rf "${d:?}"; done' EXIT
check() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; FAILS=$((FAILS + 1)); fi; }

setup() {
  W=$(mktemp -d) T=$W/root
  DIRS+=("$W")
  mkdir -p "$T/run" "$T/sys/kernel" "$T/sys/module" "$T/usr/lib/omamobile/rango-modem/modules/voice" "$T/etc/omamobile" "$W/bin"
  : > "$T/etc/omamobile/rango-modem-voice-enable"
  mkdir -p "$T/proc/sys/kernel/random"; echo "$BOOT" > "$T/proc/sys/kernel/random/boot_id"
  printf notes > "$T/sys/kernel/notes"
  printf notifier > "$T/usr/lib/omamobile/rango-modem/modules/voice/modem_notifier.ko"
  printf aoc > "$T/usr/lib/omamobile/rango-modem/modules/voice/snd-soc-lga-aoc.ko"
  cat > "$W/bin/modprobe" <<'S'
#!/bin/bash
echo "modprobe $*" >> "$OMAMOBILE_RANGO_MODEM_TEST_ROOT/log"
[[ $1 == --ignore-install ]] && mkdir -p "$OMAMOBILE_RANGO_MODEM_TEST_ROOT/sys/module/snd_soc_lga_aoc"
exit 0
S
  cat > "$W/bin/insmod" <<'S'
#!/bin/bash
T=$OMAMOBILE_RANGO_MODEM_TEST_ROOT
echo "insmod ${1##*/} ${*:2}" >> "$T/log"
[[ ${FAKE_FAIL:-} == "${1##*/}" ]] && exit 1
[[ ${FAKE_HANG:-} == "${1##*/}" ]] && sleep 60
case ${1##*/} in
  modem_notifier.ko) mkdir -p "$T/sys/module/modem_notifier" ;;
  snd-soc-lga-aoc.ko) mkdir -p "$T/sys/module/snd_soc_lga_aoc/parameters"; echo Y > "$T/sys/module/snd_soc_lga_aoc/parameters/ap_voice" ;;
esac
S
  chmod +x "$W/bin/modprobe" "$W/bin/insmod"
  sed -e "s/^NOTES=.*/NOTES=$(printf notes | sha256sum | cut -c1-64)/" \
      -e "s/^NOTIFIER=.*/NOTIFIER=$(printf notifier | sha256sum | cut -c1-64)/" \
      -e "s/^AOC=.*/AOC=$(printf aoc | sha256sum | cut -c1-64)/" "$HERE/payload/load-aoc" > "$W/load-aoc"
}
go() { OMAMOBILE_RANGO_MODEM_TEST_ROOT=$T PATH=$W/bin:$PATH bash "$W/load-aoc" 2> "$W/err" < /dev/null; }
log() { cat "$T/log" 2>/dev/null; }

setup; rm "$T/etc/omamobile/rango-modem-voice-enable"; go; rc=$?
check "switch off: the tree driver at once, nothing else" \
  "[[ $rc == 0 && \$(log) == 'modprobe --ignore-install snd_soc_lga_aoc' && ! -e $T/run/omamobile-rango-modem-aoc.lock && ! -s $W/err ]]"
setup; rm "$T/etc/omamobile/rango-modem-voice-enable"; ln -s /dev/null "$T/etc/omamobile/rango-modem-voice-enable"; go
check "symlinked switch: the tree driver" "[[ \$(log) == 'modprobe --ignore-install snd_soc_lga_aoc' ]]"

setup; go; rc=$?
check "good: exit 0" "[[ $rc == 0 ]]"
check "good: sound core, notifier, then the AoC with ap_voice=1" \
  "[[ \$(log) == \$'modprobe -a snd snd-pcm snd-soc-core\ninsmod modem_notifier.ko \ninsmod snd-soc-lga-aoc.ko ap_voice=1' ]]"
check "good: ap_voice is Y" "[[ \$(cat $T/sys/module/snd_soc_lga_aoc/parameters/ap_voice) == Y ]]"
check "good: the switch is consumed for this boot" "[[ ! -e $T/etc/omamobile/rango-modem-voice-enable && -f $T/etc/omamobile/rango-modem-voice-enable.consumed-$BOOT ]]"
go; check "second request (switch consumed): no further insmod, the no-op tree modprobe" "[[ \$(grep -c ^insmod $T/log) == 2 && \$(tail -1 $T/log) == 'modprobe --ignore-install snd_soc_lga_aoc' ]]"

setup; mkdir "$T/sys/module/modem_notifier"; go
check "notifier already loaded: not inserted again" "! log | grep -q modem_notifier && log | grep -q 'snd-soc-lga-aoc.ko ap_voice=1'"

for c in "notes:printf other > \$T/sys/kernel/notes" \
         "notifier bytes:printf x > \$T/usr/lib/omamobile/rango-modem/modules/voice/modem_notifier.ko" \
         "AoC bytes:printf x > \$T/usr/lib/omamobile/rango-modem/modules/voice/snd-soc-lga-aoc.ko" \
         "AoC missing:rm \$T/usr/lib/omamobile/rango-modem/modules/voice/snd-soc-lga-aoc.ko"; do
  setup; eval "${c#*:}"; go; rc=$?
  check "wrong ${c%%:*}: tree driver, no insmod" \
    "[[ $rc == 0 && \$(log) == 'modprobe --ignore-install snd_soc_lga_aoc' ]] && grep -q 'loading the installed tree' $W/err"
done

setup; FAKE_FAIL=snd-soc-lga-aoc.ko go
check "voice driver fails to load: tree driver" "log | tail -1 | grep -qx 'modprobe --ignore-install snd_soc_lga_aoc'"
setup; mkdir "$T/etc/omamobile/rango-modem-voice-enable.consumed-$BOOT"; go
check "switch cannot be consumed: tree driver, no insmod" \
  "[[ \$(log) == 'modprobe --ignore-install snd_soc_lga_aoc' ]] && grep -q 'could not be consumed' $W/err"
setup; printf x >> "$T/sys/kernel/notes"; go
check "a failed check still consumes the switch (one attempt per arming)" "[[ ! -e $T/etc/omamobile/rango-modem-voice-enable ]]"
setup; s=$SECONDS; FAKE_HANG=snd-soc-lga-aoc.ko go
check "a hanging load is cut at the time limit: tree driver" \
  "(( SECONDS - s < 20 )) && log | tail -1 | grep -qx 'modprobe --ignore-install snd_soc_lga_aoc'"
setup; FAKE_FAIL=modem_notifier.ko go
check "notifier fails to load: tree driver, no AoC insmod" \
  "! log | grep -q 'insmod snd-soc' && log | tail -1 | grep -qx 'modprobe --ignore-install snd_soc_lga_aoc'"

[[ $FAILS == 0 ]] && echo ALL_TESTS_PASS || { echo "TESTS_FAILED=$FAILS"; exit 1; }
