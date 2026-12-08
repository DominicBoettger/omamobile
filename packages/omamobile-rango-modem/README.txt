Rango modem preparation
=======================

On Rango the CPIF stack binds only after four runtime device tree overlays
(the S5910/CP PMIC SPMI bus, the CP shared memory, the CPIF node and the
modem's PCIe root complex), and CPIF must release the active-low
AP2CP_PARTIAL_RST_N line before it powers the CP on, or the CP takes a
partial-reset boot and stops shortly after ONLINE. This package carries
both for the d120 kernel until a Rango kernel package does.

It installs:
- /usr/lib/omamobile/rango-modem/modules/: cpif.ko and the four overlay
  modules, outside the kernel's module tree (depmod is not run; the
  installed tree stays unchanged and removal leaves nothing behind);
- /usr/lib/omamobile/rango-modem/prepare;
- the drop-in omamobile-modem.service.d/60-rango-modem-prepare.conf, which
  runs prepare as ExecStartPre.

Nothing is enabled: the modem starts only when omamobile-modem.service is
started. prepare checks the d120 kernel (release and /sys/kernel/notes),
slot B, a confirmed guarded boot, the unit's markers, an idle modem, no GPU
preparation in this boot and every module's sha256 and vermagic. It then
loads, in the tested order, s5910, cp-pmic, spmi-bitbang (installed tree),
the SPMI overlay, shm_ipc (installed tree), the CP memory overlay,
pcie-gs201-cp allow_hw=1 (installed tree), cpif, the CPIF interface overlay
and the PCIe provider overlay, and requires CPIF bound and OFFLINE and the
root complex bound. omamobile-modem-start then finds every driver it loads
already loaded. One attempt per boot; nothing is retried or unloaded; the
way back from any state is a reboot.

Building: build-modules.sh <linux clone> 1765997cd <new work dir> builds
the modules from linux-omamobile rango-wip/modem-curated against the d120
build tree with Android clang-r596125 (reproducible); copy work/modules/*.ko
to prebuilt/modules/ next to the PKGBUILD; prepare() checks the digests.

Tests: python3 -B test-prepare.py (mocked kernel and hardware).

Call audio (not in this package yet): build-voice.sh <linux clone> 1765997cd
85c51ae33 <new work dir> builds the three-module call-audio set (cpif.ko
with the modem notifier interface, modem_notifier.ko, snd-soc-lga-aoc.ko)
from the curated CPIF and the reviewed audio sources, reproducibly.
