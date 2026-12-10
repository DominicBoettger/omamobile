Rango d120 GPU preparation
==========================

rango-gpu-prep loads the two pinned PowerVR modules on a guarded Rango boot,
once per boot: by hand, or at boot through rango-gpu-boot-prepare.service
(below). The package installs no module autoload file and no initramfs
hook. The modules stay in
/usr/lib/omamobile/rango-gpu-prep/modules, outside the kernel's module tree,
and depmod is not run.

  sudo rango-gpu-prep check --firmware <local rgx.fw.signed>
  sudo rango-gpu-prep prepare --firmware <local rgx.fw.signed>

The firmware is supplied by the operator; the package holds none. Only the
pinned firmware bytes are accepted.

Before anything is loaded, the tool checks:
- the d120 kernel (release and /sys/kernel/notes);
- the installed rango-fastboot-native helper (its exact sha256);
- the Rango board and the bootloader-reported slot B;
- a root-owned boot marker holding this boot's ID:
  /var/lib/omamobile/root-boot-pending, or root-boot-ready once
  rango-boot-ready has confirmed the boot;
- systemd as PID 1, the ext4 root on /dev/sda35 and a tmpfs /run;
- no Fastboot maintenance round and an idle modem.

prepare then:
- blocks the GPU aliases for this boot;
- loads the DRM dependencies, checked by their build notes;
- sets a temporary firmware search path and loads the PFSM clock module
  and powervr.ko with async_probe=0 and the qualified options
  (exp_hw_support=1, laguna_color_render=1, laguna_test_d24s8=1,
  laguna_demand_khz=1094000, laguna_demand_hold_ms=36);
- restores the firmware search path;
- requires the exact loaded notes and parameters, both driver bindings and
  a render node of that GPU.

After the first attempt of a boot, a failure is final for that boot. The
tool neither retries nor unloads anything; reboot instead. Repeating a
successful prepare only verifies.

Building (0.1.0-4.10, test build): 0.1.0-4.9 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-tdm-1 ca8101b71: 1f7a96271 plus
ca8101b71 (dump of a fragment job the firmware resets, with its PR
partner, fence seqnos, HWRT data and every PBE emit; TDM dumps gain the
seqno and the time since the kick). Built twice with
ops/kernel/build-powervr-ko.sh (hub) to the same powervr.ko 51d67c91;
loaded build-id note cb4ae8ac. Boot helper and unit as in 0.1.0-4.1;
rango-gpu-prep differs from 0.1.0-4.9 only in its two powervr pins.

Building (0.1.0-4.9, test build): 0.1.0-4.8 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-tdm-1 1f7a96271: a55f04a32 plus
56ed51774 (a Laguna transfer context has no context state, as DDK 26.1
creates its TDM context) and 1f7a96271 (dump of a TDM job the firmware
resets). Built twice with ops/kernel/build-powervr-ko.sh (hub) to the
same powervr.ko 4f793e66; loaded build-id note 063b3411. Boot helper and
unit as in 0.1.0-4.1; rango-gpu-prep differs only in its two powervr pins.

Building (0.1.0-4.8, test build): 0.1.0-4.1 (the M3 package: boot
preparation, release module) with 0.1.0-3.2's powervr.ko, for runs that
start from M3. linux-omamobile rango-wip/pvr-laguna-zls-1 a55f04a32:
5f2b2d579 (the release module's base) plus f69cfbd23 (background clear
values on every Laguna fragment job) and the quirks LGA3 to LGA6. Built
twice with ops/kernel/build-powervr-ko.sh (hub) to the same powervr.ko
f465e5d1; loaded build-id note 9213484b. Boot helper and unit as in
0.1.0-4.1; rango-gpu-prep differs only in its two powervr pins.

Building (0.1.0-3): clk-lga-gpu-pf-state.ko comes from the
linux-omamobile tag rango-tested/gpu-d120-modules, powervr.ko from
rango-wip/gpu-reset-eio-2 5f2b2d579 (that tag plus one commit: after a
guilty firmware context reset the context's jobs end with -EIO when the
firmware timeline retires them). 5f2b2d579 has the same tree as
f03f19110, from which test build 0.1.0-2.7 took this powervr.ko; the
release reuses that file, run on the device in hub runs
20261208-gpu-reset-fault-2 and 20261208-gpu-vtxin-1. Both are built as external modules against the d120
kernel build tree with Android clang-r596125, the way
work/rango-d120-gpu-timing/build-modules does; the module embeds its source
path, so the source is mounted at the path of the original stage (with that,
the tag rebuilds to 0891ed12 bit for bit):
- clk-lga-gpu-pf-state.ko, sha256 cecbddc7534be75a4de7891aa3df9f54bcd31a89f6e25a1c12a685857f1ada95;
- powervr.ko, sha256 feae56bd873c42033a1c2ec605e6fab71858982d0247db5f83af6f3979203920.
Put them in prebuilt/modules/ next to the PKGBUILD; prepare() checks both
digests.

Boot preparation (0.1.0-4)
--------------------------
rango-gpu-boot-prepare.service runs before the display manager and only
when both hold:
- the firmware is kept on the phone in
  /var/lib/omamobile-vendor/gpu/rgx.fw.signed (folder root 0700, file root
  0600; put there by the operator, never in a package or image);
- the automatic login session is PowerVR (rango-session-default powervr).
Otherwise it is skipped and nothing happens.

The unit is static (0.1.0-4.1): it has no [Install] section, and the
package's link in graphical.target.wants pulls it in. systemctl
is-enabled reports "static"; removing the package removes the unit.

It writes and syncs an attempt marker with the boot ID, runs
rango-gpu-prep prepare with that firmware (60 s at most), and removes the
marker. A marker from another boot means that boot died while preparing.

Any failure (rango-gpu-prep refuses or fails, the firmware's owner or mode
is wrong, a marker from another boot, the 60 s timeout) falls back once:
the automatic login becomes the software session until someone runs
rango-session-default powervr again; the unit fails;
/var/lib/omamobile-vendor/gpu/last-failure and the journal
(RANGO_GPU_BOOT_PREPARE=fallback reason=...) say why. There is no retry.

The modem must be idle for rango-gpu-prep; the unit runs before
omamobile-modem.service. A boot with a prepared GPU and a started modem is
not tested.

Tests: python3 -B test-gpu-prep.py (mocked hardware and kernel) and
python3 -B test-boot-prepare.py (the boot helper against a fake root with
the real rango-session-default).
