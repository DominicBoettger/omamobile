Rango d120 GPU preparation
==========================

rango-gpu-prep loads the two pinned PowerVR modules on a guarded Rango boot,
once per boot and only on request. The package installs no systemd unit,
no module autoload file and no initramfs hook. The modules stay in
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

Building (0.1.0-3.2, test build for the TDM transfers): as 0.1.0-3.1,
except powervr.ko, which comes from linux-omamobile
rango-wip/pvr-laguna-zls-1 a55f04a32: 1c0d378ac plus four commits behind
quirks the release ICD does not use: 5af863690 (colour attachments,
LGA4), 33f8da7ae (multisampling, LGA5), 74414ac66 (the depth-only render
bit with LGA4) and a55f04a32 (transfer jobs as TDM commands, LGA6; without
LGA6 a Laguna device now refuses transfer jobs). Built twice with
work/oma-gpu-build/kmod/build-powervr-ko.sh to the same file, which in the
same setup rebuilds 1c0d378ac to fc4cc640:
- powervr.ko, sha256 f465e5d11d28717a7758af9970d3661426bcbfa9e8d298e4004bd3c5be0e7ca5;
  rango-gpu-prep pins it and its loaded build-id note (9213484b...).

Building (0.1.0-3.1, test build for R-061 step B): as 0.1.0-3 below,
except powervr.ko, which comes from linux-omamobile rango-wip/pvr-laguna-zls-1
1c0d378ac: 5f2b2d579 plus two commits, f69cfbd23 (the background clear
values on every Laguna fragment job) and 1c0d378ac (every linear
depth/stencil format behind the quirk LGA3, 0x4c474133). Built with
work/oma-gpu-build/kmod/build-powervr-ko.sh, which rebuilds 5f2b2d579 to
feae56bd bit for bit:
- powervr.ko, sha256 fc4cc64004517ab1e298ed63728cdfd56404805654add5314af847055943a997;
  rango-gpu-prep pins it and its loaded build-id note (88fff506...).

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

Tests: python3 -B test-gpu-prep.py (mocked hardware and kernel).
