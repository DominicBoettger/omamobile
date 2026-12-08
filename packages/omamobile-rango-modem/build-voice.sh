#!/usr/bin/env bash
# Build the Rango call-audio module set (cpif.ko with the modem notifier
# interface, modem_notifier.ko, snd-soc-lga-aoc.ko) as one external build
# against the neutral d120 O= tree, and strip debug info. Host only.
#   build-voice.sh <linux clone> <cpif commit> <audio commit> <new work dir>
# cpif comes from <cpif commit> (drivers/soc/google/cpif), the notifier and
# AoC sources from <audio commit> (drivers/soc/google/modem_notifier.c,
# include/soc/google/modem_notifier.h, sound/soc/google/lga-aoc-audio.c).
# The Kbuild below is the one of the reviewed U1/d120 voice sets.
set -euo pipefail
clone=$1 cpif=$2 audio=$3 work=$4
O=/dev/shm/rango-rsbm-display120.XVm8h4          # neutral d120 O= tree (1e229261f)
TC=/home/dob/Development/omamobile/toolchain/clang-r596125/bin
test -z "$(git -C "$clone" diff --name-only 1e229261f "$cpif" -- include arch/arm64/include scripts Makefile)"
[[ ! -e $work ]] || { echo "work dir exists: $work" >&2; exit 2; }
mkdir -p "$work/source" "$work/build" "$work/modules" "$work/a"
git -C "$clone" archive "$cpif" drivers/soc/google/cpif | tar -x -C "$work/a"
mv "$work/a/drivers/soc/google/cpif" "$work/source/cpif"
git -C "$clone" show "$audio:drivers/soc/google/modem_notifier.c" > "$work/source/modem_notifier.c"
git -C "$clone" show "$audio:include/soc/google/modem_notifier.h" > "$work/source/modem_notifier.h"
git -C "$clone" show "$audio:sound/soc/google/lga-aoc-audio.c" > "$work/source/lga-aoc-audio.c"
cat > "$work/source/Kbuild" <<'KB'
obj-m := modem_notifier.o snd-soc-lga-aoc.o cpif/
snd-soc-lga-aoc-y := lga-aoc-audio.o
subdir-ccflags-y := -DCONFIG_GOOGLE_MODEMCTL_MODULE=1 -include $(srcroot)/modem_notifier.h
CFLAGS_lga-aoc-audio.o := -DCONFIG_SND_SOC_GOOGLE_LGA_AOC_VOICE_MODULE=1
KB
export PATH=$TC:$PATH
src=/usr/src/omamobile-rango-modem/voice
map="-fdebug-prefix-map=$work/source=$src/source -fdebug-prefix-map=$work/build=$src/build"
make -C "$O" ARCH=arm64 LLVM=1 W=1 "KCFLAGS=$map" M="$work/source" MO="$work/build" -j8 modules > "$work/BUILD.log" 2>&1
! grep -q 'warning:' "$work/BUILD.log"
llvm-strip --strip-debug -o "$work/modules/cpif.ko" "$work/build/cpif/cpif.ko"
llvm-strip --strip-debug -o "$work/modules/modem_notifier.ko" "$work/build/modem_notifier.ko"
llvm-strip --strip-debug -o "$work/modules/snd-soc-lga-aoc.ko" "$work/build/snd-soc-lga-aoc.ko"
(cd "$work/modules" && sha256sum *.ko)
