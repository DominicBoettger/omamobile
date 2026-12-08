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

Call audio (0.2.0): cpif.ko carries the modem notifier interface, and the
package adds modem_notifier.ko and the call-audio AoC driver
snd-soc-lga-aoc.ko (ap_voice parameter). /usr/lib/modprobe.d/
60-rango-modem-voice.conf makes load-aoc the install command for
snd_soc_lga_aoc, so the boot load (modules-load.d of the device package)
and the platform alias both go through it: it checks the d120 kernel and
both modules' sha256, loads the sound core from the tree, then
modem_notifier.ko and snd-soc-lga-aoc.ko ap_voice=1 from this package. On
any failed check or load it loads the installed tree's driver instead, as
without this package, and prepare refuses the modem start in that boot (it
requires modem_notifier and ap_voice=Y). The installed module tree is not
changed. While 0.2.0 is installed every boot binds the call-audio driver;
the way back is the signed 0.1.0-1 package (or removal) and a reboot.

build-voice.sh <linux clone> 1765997cd 85c51ae33 <new work dir> builds
cpif.ko, modem_notifier.ko and snd-soc-lga-aoc.ko from the curated CPIF and
the reviewed audio sources, reproducibly; the four overlays come from
build-modules.sh as before.

Tests: python3 -B test-prepare.py; bash test-load-aoc.sh.
