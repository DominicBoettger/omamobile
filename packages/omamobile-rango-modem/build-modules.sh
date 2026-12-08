#!/usr/bin/env bash
# Build the five modules of omamobile-rango-modem (cpif.ko and the four
# Rango overlay modules) from a git archive of a pushed linux-omamobile
# commit, against the neutral d120 O= tree, and strip debug info.
# Host only. Usage: build-modules.sh <linux clone> <commit> <work dir>
# The debug prefix maps make the result independent of the work dir.
set -euo pipefail
clone=$1 commit=$2 work=$3
O=/dev/shm/rango-rsbm-display120.XVm8h4          # neutral d120 O= tree (1e229261f)
TC=/home/dob/Development/omamobile/toolchain/clang-r596125/bin
test -z "$(git -C "$clone" diff --name-only 1e229261f "$commit" -- include arch/arm64/include scripts Makefile)"
[[ ! -e $work ]] || { echo "work dir exists: $work" >&2; exit 2; }
mkdir -p "$work/src" "$work/out-cpif" "$work/out-ovl" "$work/modules"
git -C "$clone" archive "$commit" drivers/soc/google/cpif drivers/soc/google/rango-modem-overlays | tar -x -C "$work/src"
export PATH=$TC:$PATH
src=/usr/src/omamobile-rango-modem
mapc="-fdebug-prefix-map=$work/src/drivers/soc/google/cpif=$src/cpif -fdebug-prefix-map=$work/out-cpif=$src/build-cpif"
mapo="-fdebug-prefix-map=$work/src/drivers/soc/google/rango-modem-overlays=$src/overlays -fdebug-prefix-map=$work/out-ovl=$src/build-overlays"
make -C "$O" ARCH=arm64 LLVM=1 W=1 "KCFLAGS=$mapc" M="$work/src/drivers/soc/google/cpif" MO="$work/out-cpif" -j8 modules > "$work/BUILD-cpif.log" 2>&1
make -C "$O" ARCH=arm64 LLVM=1 W=1 "KCFLAGS=$mapo" M="$work/src/drivers/soc/google/rango-modem-overlays" MO="$work/out-ovl" -j8 modules > "$work/BUILD-ovl.log" 2>&1
! grep -q 'warning:' "$work/BUILD-cpif.log" "$work/BUILD-ovl.log"
llvm-strip --strip-debug -o "$work/modules/cpif.ko" "$work/out-cpif/cpif.ko"
for m in rango-cpif-interface rango-cpif-memory rango-pcie-provider rango-spmi-overlay; do
    llvm-strip --strip-debug -o "$work/modules/$m.ko" "$work/out-ovl/$m.ko"
done
(cd "$work/modules" && sha256sum *.ko)
