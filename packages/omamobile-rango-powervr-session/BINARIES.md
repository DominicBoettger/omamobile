# Binaries of the 0.1.0-4.4 test payload (goal 2, depth/stencil fix)

0.1.0-4.4 is a test build, not a release: the 0.1.0-4 payload with one
change, the Vulkan ICD. Its `profile-input.tar.gz` (sha256
`75266243da91b02579874036b7b3581bd31898e7dce5791d38717e984447a433`) comes from 3.12's input through
rango-integration `ops/gpu/session-pkg/make-variant.py` (`--icd`,
`--powervr-note` eb0f12a6), the same as 0.1.0-4's.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `a7312175d9891a80e3a1dc44c66e514df72883de6931ab4c346d5a6e0e394db1` | DominicBoettger/mesa `rango-wip/pvr-zls-fix-diag` 9ef91876 = `rango-wip/pvr-zls-fix` 830d2041 (the release ICD source f802c16c, without the R-041 sampler fix f1c29537; the corrected ISP_ZLSCTL load/store bit positions 7bf19fea, both aspects of a shared D24S8 stored together 830d2041) + the four rango-diag commits of 0.1.0-4.3's ICD, their bit names corrected |

The ICD is built with the recipe below. The fix is the goal-2 candidate:
the fields named bit 9 a depth store and bit 13 a stencil store, while
CP4A uses bits 9/13 for depth load/store and 8/12 for stencil load/store,
so GL passes through Zink stored depth without stencil and the GPU wrote
outside the image. The fragment-job log and the store switch work as in
0.1.0-4.3 (off unless switched on under /run/rango-diag or by the
process's environment). It sorts above 0.1.0-4.3 and below a release
0.1.0-5. Its hub run (20261208-gpu-goal2-fix-1) reinstalls 0.1.0-4 at the
end.

<!-- SPDX-License-Identifier: MIT -->
# Binaries of the 0.1.0-4.3 test payload (goal 2, depth/stencil diagnosis)

0.1.0-4.3 is a diagnostic test build, not a release: the 0.1.0-4 payload
below with one change, the Vulkan ICD. Its `profile-input.tar.gz` (sha256
`58922fe18d20fb1cba9c02b168b7871f3cc1d5a0feacf3d5219ba8db606925f1`) comes from 3.12's input through
rango-integration `ops/gpu/session-pkg/make-variant.py` (`--icd`,
`--powervr-note` eb0f12a6), the same as 0.1.0-4's.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `77667404b8a97c53f5b5e30357380a930f88ab57132ae5aade5455bdb74f1b18` | DominicBoettger/mesa `rango-wip/pvr-zls-diag` 43fd2564 = `rango-wip/pvr-frag-diag-rel` 43ba7685 (0.1.0-4.2's ICD source) + one rango-diag commit |

The ICD is built with the recipe below. Like 0.1.0-4.2's, it logs
fragment jobs to `/run/rango-diag/frag-<pid>.log` only when
`/run/rango-diag/frag` exists when a Vulkan process starts. Each logged
job also carries its depth/stencil state (ISP_ZLSCTL decoded, the ZLS
words, load/store bases and strides, the attached depth and stencil
images and layouts, the render area, the fragment firmware stream), and
jobs that store depth or stencil are logged past the first 200 jobs.
`RANGO_DIAG_NO_ZLS_STORE` (z, s or zs) in a process's environment, or
the file `/run/rango-diag/no-zls-store`, clears that process's depth
and/or stencil store enables: a diagnostic switch only, never for a
release. It sorts above 0.1.0-4 and below a release 0.1.0-5. Its hub run
(20261208-gpu-goal2-zls-1) reinstalls 0.1.0-4 at the end.

# Binaries of the 0.1.0-4 payload

Release 0.1.0-4 is the tested 0.1.0-3.12 payload (described below) with a
new Vulkan ICD, pinned to the powervr.ko of gpu-prep 0.1.0-3. It was built
with this PKGBUILD from a `profile-input.tar.gz` (sha256
`2b7d80d47e72d09edf8d93b4ee740d8f5711fa8154cb7d255b562e0e068ae82d`), made from 3.12's input by rango-integration
`ops/gpu/session-pkg/make-variant.py` (`--icd`, `--powervr-note`), which
replaces the ICD and the powervr note in `payload/HOST-SHA256SUMS` and
`payload/SHA256SUMS` and nothing else.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `7e3ca1c3b62d925ec8297f9402e10b2e6ac68208f41b068062ca9c5bbff9e5db` | DominicBoettger/mesa `rango/pvr-d120-icd-2` f802c16c, see below |
| `Hyprland`, `lib/libgallium-26.2.4-arch1.1.4.omamobile4.so` | as in 3.12 | unchanged |

`payload/HOST-SHA256SUMS` pins the loaded powervr build-id note
`eb0f12a69515635a810f6e4fac48bcb5dad667d4ee93708942a91df7574420e6`, the powervr.ko of omamobile-rango-gpu-prep 0.1.0-3
(linux-omamobile `rango-wip/gpu-reset-eio-2` 5f2b2d579); the other pins
are those of 3.12.

The ICD branch is the tested da2f752a (tag `rango-tested/pvr-d120-icd`)
plus, in this order:
1. 965512a2 "pvr/volcanic: drop draws without a bound graphics pipeline";
2. dd426fce "pvr/volcanic: stop limiting vertex shaders to 32 input
   dwords";
3. d65ba568 "pco/volcanic: count coefficient registers by component";
4. 9fc451c3 "pvr/volcanic: refuse pipelines whose sizes do not fit the
   state fields";
5. b213a182 "pvr/volcanic: refuse fragment shaders with more than 256
   shared registers";
6. 2ad82936 "pvr/winsys: report a refused job submission as a lost device"
   (abb9151b on the test branch);
7. f802c16c "pvr/volcanic: signal the points of a submit refused with a
   lost device" (661cd194 on the test branch).
On the device: 1 in hub run 20261208-gpu-guard-1 (session 3.23); 1-4 in
20261208-gpu-vtxin-1 (3.26: Omaphone draws on PowerVR, screenshot within
0.010 % of software); 6-7 in 20261208-gpu-icd-reset-2 (3.27: a guilty
reset ends in VK_ERROR_DEVICE_LOST, the app closes). 5 changes nothing for
shaders within its limit (drm-shim, all 21 GSK programs byte-identical).
The fragment-job log of the test branch (60681e0c, 3d1b80a1) is not in it.
The release package itself is qualified by hub run 20261208-gpu-release-1.

Build recipe (as for the tested ICD, which it rebuilds byte for byte from
da2f752a): `git archive` of the commit, built in the ALARM image
`omamobile-alarm-build:c63e359338512874` (meson 1.12.1, gcc 16.1.1, llvm/clang 23.1.5) at the
path `/out/d120-pvr-submit-timing` with
`meson setup build source -Dbuildtype=release -Dprefix=/opt/pvr-volcanic
-Dlibdir=lib -Dbuild-tests=false -Degl=disabled -Dgallium-drivers=
-Dgbm=disabled -Dglx=disabled -Dllvm=enabled -Dplatforms=wayland
-Dvideo-codecs= -Dvulkan-drivers=imagination` and
`ninja -C build src/imagination/vulkan/libvulkan_powervr_mesa.so`.

The package archive is `omamobile-rango-powervr-session-0.1.0-4-aarch64.pkg.tar.zst`
(sha256 `e6fe9485528229c6817c4e4142ae87a998ed7f53c2ff02240e6db962911db04e`, SOURCE_DATE_EPOCH 1796694723,
`.pkg.tar.zst`).

## The tested 0.1.0-3.12 payload

The installed package 0.1.0-3.12 was built with this PKGBUILD from a
`profile-input.tar.gz` (sha256 `b7f447bc24d66693187d0bfe949afbdacac7be25c3de9d485ad38d69c0ccc474`)
that holds the text files in this directory plus three binaries. The
binaries are not in git. Their sources:

| Payload file | sha256 | Source |
| --- | --- | --- |
| `Hyprland` | `434d80e272dc5e98215aba6730a75bb9ff39b5777874e75d88156020b4dccdb3` | Hyprland v0.57.0 `0aa6745f`, the six patches of the omamobile `packages/hyprland` recipe at 4bae675, `hyprland/rgbx-uniform-discard.patch` and `hyprland/touch-monitor-disappeared.patch`; see `Hyprland-BUILD.txt` |
| `lib/libvulkan_powervr_mesa.so` | `407b6f54132496a0e6c4e4b810666c7f3307e3ccd0274b4951839a9da8b5f418` | DominicBoettger/mesa tag `rango-tested/pvr-d120-icd` (da2f752a; replaced 501db903, tree equal) |
| `lib/libgallium-26.2.4-arch1.1.4.omamobile4.so` | `553e461d54141612dd72a698cd46a86747bb9bc84fdab32d909391cb1dbb65f2` | DominicBoettger/mesa tag `rango-tested/zink-d120-carrier` (9c079a50; replaced 745640ca, tree equal) |

Both Mesa tags are tree-equal to the build sources of the tested binaries;
a rebuild from them that is not byte-identical is a new build and needs its
own device run. `payload/HOST-SHA256SUMS` pins the d120 DSI host-reset
kernel (notes `912db8b1`) and the `rango-tested/gpu-d120-modules` pair.

The package archive was `omamobile-rango-powervr-session-0.1.0-3.12-aarch64.pkg.tar.zst`
(sha256 `00a9712d890deb7cbbdc0c5f13fffa1c5cd00c5f625633a9147287f0d97f5600`).
`test-profile.py` replays the scripts against a fake root and needs the
three binaries in `payload/`.
