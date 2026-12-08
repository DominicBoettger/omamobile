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

Call audio (0.2.0, opt-in): the package also carries the call-audio set in
modules/voice/ (cpif.ko with the modem notifier interface,
modem_notifier.ko and the AoC driver snd-soc-lga-aoc.ko with its ap_voice
parameter) and /usr/lib/modprobe.d/60-rango-modem-voice.conf, which makes
load-aoc the install command for snd_soc_lga_aoc (boot load from the
device package's modules-load.d and the platform alias alike).

Without the switch file /etc/omamobile/rango-modem-voice-enable nothing
changes against 0.1.0: load-aoc loads the installed tree's driver at once
(modprobe --ignore-install) and prepare loads the 0.1.0 set. The switch
arms the next boot only: load-aoc first consumes it (renames it to
rango-modem-voice-enable.consumed-<boot id> and syncs; if that fails, the
tree's driver), so a hang or crash of the call-audio driver cannot repeat
in the following boot. It then checks the d120 kernel and both modules'
sha256, loads the sound core from the tree, then modem_notifier.ko and
snd-soc-lga-aoc.ko ap_voice=1, each step bounded to 10 s; on any failure
it loads the tree's driver. prepare loads voice/cpif.ko and requires the
notifier and ap_voice=Y only in the boot that consumed the switch. The
installed module tree is never changed.

build-voice.sh <linux clone> 1765997cd 85c51ae33 <new work dir> builds
the call-audio set (prebuilt/modules/voice/) from the curated CPIF and the
reviewed audio sources, reproducibly; cpif.ko and the four overlays come
from build-modules.sh as before.

Tests: python3 -B test-prepare.py; bash test-load-aoc.sh.
