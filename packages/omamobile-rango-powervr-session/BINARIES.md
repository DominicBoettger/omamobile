<!-- SPDX-License-Identifier: MIT -->
# Binaries of the 0.1.0-5.8 test payload

Test release 0.1.0-5.8 is the 0.1.0-5 payload (described below) with a
new Vulkan ICD and nothing else changed. It is a test package for the hub
run r064-1, a diagnostic, not a release. Against 0.1.0-5.5 (the r054-1
package, described next) only the ICD differs. It was built with this
PKGBUILD from a `profile-input.tar.gz` (sha256
`694543b8efd03de74192b52c808f7edf8f8d18efc2f2f8482614fc44760e3593`), made from 0.1.0-5's input (5fe62032) by
rango-integration `ops/gpu/session-pkg/make-variant.py --icd`. Against
0.1.0-5's input only the ICD and its `payload/SHA256SUMS` line differ.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `721716c4e94ee2aba56a30f1101614559420e8c5947c67ad804501e573ee320f` | DominicBoettger/mesa `rango-wip/pvr-r064-1` bceb51f4fb3, see below |

The ICD branch is 0.1.0-5.5's ICD source 54bc6393c79 plus three commits
for R-064: a9f79bea911 "pco: lower texture projectors in NIR on
Volcanic", 1464f1e5f9c "pco/volcanic: W2[14] of a sample is its array
flag" and bceb51f4fb3 "pco: sample array textures in hardware on
Volcanic". A sample of an array texture read layer 0; it now passes the
layer as a sample coordinate with the array flag set. The layer is not
clamped yet (no layer count in the Volcanic texture state of a LINEAR
image), so this ICD is for the diagnostic run only. The ICD is built
with the tested-ICD recipe below, from a `git archive` of bceb51f4fb3.

## Binaries of the 0.1.0-5.5 test payload

Test release 0.1.0-5.5 is the 0.1.0-5 payload (described below) with a
new Vulkan ICD and nothing else changed. It is a test package for the hub
run r054-1, not a release. Against 0.1.0-5.4 (the r040-fix-3 package,
described next) only the ICD differs. It was built with this PKGBUILD from
a `profile-input.tar.gz` (sha256
`4962766a99fef8c5cacf749c0fef30a7cb0a7f1313aa281c396836e95247f343`), made from 0.1.0-5's input (5fe62032) by
rango-integration `ops/gpu/session-pkg/make-variant.py --icd`. Against
0.1.0-5's input only the ICD and its `payload/SHA256SUMS` line differ.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `abbef5afe12ba2f9363361f4f916e33d518322cef91b0f9a666a43d92840f09d` | DominicBoettger/mesa `rango-wip/pvr-r054-2` 54bc6393c79, see below |

The ICD branch is 0.1.0-5.4's ICD source 14d8a58c32a plus one commit:
54bc6393c79 "pco: fetch texels through the point sampler, also for
combined samplers". A texel fetch (`texelFetch`, OpImageFetch) on a
combined image/sampler ran through that sampler's state, so a LINEAR
sampler averaged neighbouring texels (R-054). The fetch now always uses
the point sampler. The ICD is built with the tested-ICD recipe below,
from a `git archive` of 54bc6393c79.

## Binaries of the 0.1.0-5.4 test payload

Test release 0.1.0-5.4 is the 0.1.0-5 payload (described below) with a
new Vulkan ICD and nothing else changed. It is a test package for the hub
run r040-fix-3, not a release. Against 0.1.0-5.2 (the r040-fix-2 package,
described next) only the ICD differs. It was built with this PKGBUILD from
a `profile-input.tar.gz` (sha256
`78b020b97701757f584f99cff17bd270d0961a4c26d0ec46e8ba23e366034e82`), made from 0.1.0-5's input (5fe62032) by
rango-integration `ops/gpu/session-pkg/make-variant.py --icd`. Against
0.1.0-5's input only the ICD and its `payload/SHA256SUMS` line differ.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `08c90198ccf567d2aa30e532afba4b8050ab84a600f22075b0083f7f4fb4b8f9` | DominicBoettger/mesa `rango-wip/pvr-r040-2` 14d8a58c32a, see below |

The ICD branch is 0.1.0-5.2's ICD source 52d3868d508 plus one commit:
14d8a58c32a "pco: report Volcanic mip level counts, not the count minus
one". IMAGE_WORD2 holds the level count minus one; the texture query
returned the raw field, so `textureQueryLevels` read one level too few
(r040-fix-2: probe 3/9). The ICD is built with the tested-ICD recipe
below, from a `git archive` of 14d8a58c32a.

## Binaries of the 0.1.0-5.2 test payload

Test release 0.1.0-5.2 is the 0.1.0-5 payload (described below) with a
new Vulkan ICD and nothing else changed. It is a test package for the hub
run r040-fix-2, not a release. It was built with this PKGBUILD from a
`profile-input.tar.gz` (sha256
`13be5617abc40d55c37e630aa58cf155d637df4c631c1d39314044342b41d4c5`), made from 0.1.0-5's input (5fe62032) by
rango-integration `ops/gpu/session-pkg/make-variant.py --icd`. Against
0.1.0-5's input only the ICD and its `payload/SHA256SUMS` line differ.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `lib/libvulkan_powervr_mesa.so` | `274902120e57f2ce67f6a3680305a4219b62078282ba88e71252e21b4be2bc67` | DominicBoettger/mesa `rango-wip/pvr-r040-2` 52d3868d508, see below |

The ICD branch is 0.1.0-5's ICD source 8b44a70e (`rango-wip/pvr-release-5`)
plus two commits for R-040: 75605879ea6 "pvr/volcanic: give texture
queries the image state words in shared registers" and 52d3868d508 "pco:
read Volcanic image state for texture and image queries". Volcanic binds
images by texture state heap index, so its shared registers held no image
state and every textureSize, imageSize, textureQueryLevels and
textureSamples returned defaults; GSK's straight-alpha convert pass then
read only one texel per texture. The ICD is built with the tested-ICD
recipe below, from a `git archive` of 52d3868d508.

## Binaries of the 0.1.0-5 payload

Release 0.1.0-5 is the 0.1.0-4 payload (described below) with a new
Vulkan ICD and `QSG_RHI_BACKEND=vulkan` exported by `run-session`, so Qt
Quick apps render through Vulkan as the shell does. Everything else is
unchanged, including the pin to the powervr.ko of gpu-prep 0.1.0-3. It
was built with this PKGBUILD from a `profile-input.tar.gz` (sha256
`5fe62032969024f9b893886a48186d738f2dae0e6c451ba7790a8949deb6ecb1`), made by rango-integration
`ops/gpu/session-pkg/make-variant.py` with `--run-session` from the
ICD-only input `9f0827b5375e65c7449db0b89432dd22f74d192ca20267d76f8a4700882e00c5`, which came from 3.12's input with
`--icd` and `--powervr-note` eb0f12a6, as 0.1.0-4's.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `run-session` | `60f5c41d06a109f19c512ca91d6be7bd35057cc3f3da1a23e9b95b09c332f225` | this repository, `payload/run-session` |
| `lib/libvulkan_powervr_mesa.so` | `681950e705fbf05ddc591a88a8642e167006f81a315fcb8e0b2d8f31cd3f8f24` | DominicBoettger/mesa `rango-wip/pvr-release-5` 8b44a70e, see below |

The ICD branch is 0.1.0-4's ICD source f802c16c (`rango/pvr-d120-icd-2`)
plus, in this order:
1. f1c29537 "pvr/volcanic: pack the sampler's LOD clamp and bias" (R-041;
   hub run r041-sampler-1 PASS);
2. 5ee24b6e "pvr/csbgen: correct the Volcanic ISP_ZLSCTL load and store
   bit positions" (cherry-pick of 7bf19fea; goal 2, R-024);
3. 8b44a70e "pvr/volcanic: store both aspects of a shared D24S8
   attachment together" (cherry-pick of 830d2041; goal 2).

Commits 2 and 3 were tested on the device as 0.1.0-4.4 (hub run
goal2-fix-1, with a diagnostic fragment-job log that this release does
not carry). The release ICD carries no diagnostics. The ICD is built with
the tested-ICD recipe below, from a `git archive` of 8b44a70e.

## Binaries of the 0.1.0-4 payload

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
