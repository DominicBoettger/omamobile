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

Building (0.1.0-4.2): 0.1.0-4.1 (the boot preparation below) with the
powervr.ko of the RT-stall test build 0.1.0-3.3. As 0.1.0-3, except
powervr.ko, which comes from linux-omamobile rango-wip/pvr-mmu-cached-pt-1
2f39c0bbf: 5f2b2d579 plus two commits, 21843f6ee (the MMU page tables are
written through the cached linear map and cleaned per table with
dma_sync, instead of a write-combined vmap read uncached per page; the
removal cascade now syncs the parent entries it clears) and 2f39c0bbf
(new buffer objects are no longer cleaned and zeroed a second time).
Built twice with work/oma-gpu-build/kmod/build-powervr-ko.sh to the same
file, which in the same setup rebuilds 1c0d378ac to fc4cc640:
- powervr.ko, sha256 73b1188c53c79b156ec75041ff1fa84e54470ed2b7844db670a029fb7a66b550;
  rango-gpu-prep pins it and its loaded build-id note (27a952bf...).
Building (0.1.0-6): 0.1.0-4.2 (the boot preparation below and the RT-stall
module's boot parts) with the powervr.ko of linux-omamobile
rango-wip/pvr-laguna-3.4-tdmctx-1 ca36de013: 0.1.0-4.2's module (the
RT-stall fix, cached MMU page tables) plus the Laguna quirks LGA3 to LGA6
(Laguna depth and stencil, colour attachments, multisampled render jobs and
TDM transfer jobs, each opted into by the ICD), the depth and stencil clear
values for every fragment job, and Laguna transfer contexts created without
a context state (as DDK 26.1). ca36de013 is 2a992d719 (0.1.0-5's module)
plus 56ed51774, the tree of 0.1.0-4.11's first commit, without the reset
dumps. It replaces 0.1.0-5, which was never installed. Built twice with
ops/kernel/build-powervr-ko.sh (hub) to the same file:
- powervr.ko, sha256 aee0b9c4e7a100a189f1de902877d9c96ba1d5702f8ba6b520f9d16985f7f100;
  rango-gpu-prep pins it and its loaded build-id note (16ef0f46...).
Building (0.1.0-6.1, test build): 0.1.0-6 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-3.4-tdm-1 c933f6967: ca36de013's tree
(0.1.0-6's module) plus 1d1fdcbae and c933f6967, which log a Laguna TDM or
fragment job the firmware resets (firmware state, CDM/SPU, PDS/USC, USC
checksum, firmware trace; with a limit). The same file as 0.1.0-4.11's
module. For diagnosis runs only; the way back is 0.1.0-6.
- powervr.ko, sha256 40a0d5565af138b8bcaba6901ab8e974ed6cb1f1ccc2ee8d73d77d7a1c47e749;
  rango-gpu-prep pins it and its loaded build-id note (1d82c8b5...).
Building (0.1.0-6.2, test build): 0.1.0-6.1 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-3.4-eotdump-1 9c020556b: c933f6967
plus a fragment reset dump of the end-of-tile program as the GPU reads it
at the reset (16 dwords of the PDS data segment, 32 dwords of the USC code
its DOUTU starts). For diagnosis runs only; the way back is 0.1.0-6.
- powervr.ko, sha256 e93cc1762cc9766026dbaadfc1fa3dda59f967a433df776ae92a15a2f0d52dd4;
  rango-gpu-prep pins it and its loaded build-id note (18c2fc60...).
Building (0.1.0-6.3, test build): 0.1.0-6.2 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-3.4-zlstw-1 d856e348d: 9c020556b, a
comment move (36e264728) and a ZLS check that also takes stock's twiddled
depth/stencil plane (word 0 bit 22, power-of-two log2 sizes, word 2 zero).
For diagnosis runs only (a 4x depth/stencil store in stock's layout); the
way back is 0.1.0-6.
- powervr.ko, sha256 4385407f50afbc195344ad83a85a158f2a7d41eb1240524237b80266eec21ac9;
  rango-gpu-prep pins it and its loaded build-id note (c5a6ea8a...).
Building (0.1.0-6.4, test build): 0.1.0-6.3 with the powervr.ko of
linux-omamobile rango-wip/pvr-laguna-3.4-zlspitch-1 fe6a8ade2: d856e348d
plus a ZLS check that takes a linear depth/stencil pitch only in 8-pixel
steps (the store rounds it up to 8 pixels; stock aligns it so). For
diagnosis and gate runs with an ICD that aligns the pitch; the way back is
0.1.0-6.
- powervr.ko, sha256 d27a68749ba4a406e28c100c2939027d7a908906d7c75861775c882e1163749b;
  rango-gpu-prep pins it and its loaded build-id note (b95f220a...).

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
