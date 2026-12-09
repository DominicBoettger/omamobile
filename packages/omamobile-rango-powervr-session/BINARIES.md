<!-- SPDX-License-Identifier: MIT -->
# The session marker (from 0.1.0-6)

`run-unlayered --on` (run-gpu's mode) also exports `RANGO_PVR_SESSION=1`
and clears an inherited value. device-rango's `rango-monitors.lua`
selects the 120 Hz panel modes on that marker from 0.1.5-3 on; before, it
keyed only on `RANGO_PVR_CACHED_UPLOAD_ICD`, the variable of the Zink
carrier's cached-upload bridge. The preload, the carrier and the
cached-upload environment are unchanged: the carrier is active on the
phone (system Mesa 1:26.2.4-1.4, same soname) and was part of every
qualification of 0.1.0-5. `PKGBUILD` depends on
`omamobile-device-rango>=0.1.5-3` so both are installed together.

`run-session` no longer exports `EGL_PLATFORM=gbm` and unsets an
inherited one (R-056). Hyprland v0.57.0 (`src/render/OpenGL.cpp`) and
Aquamarine v0.16.0 (`src/backend/drm/Renderer.cpp`) open their EGL
displays with `eglGetPlatformDisplayEXT(EGL_PLATFORM_GBM_KHR or
EGL_PLATFORM_DEVICE_EXT)`; Mesa reads `EGL_PLATFORM` only in
`eglGetDisplay` (`_eglGetNativePlatform`). So the variable only reached
the session's clients, where Mesa took a native `wl_display` for a GBM
device and `eglInitialize` failed (SDL, GLFW, eglut, es2gears).

`run-session` also aligns the systemd --user activation environment
with the session before it starts the compositor (R-055). The user
manager outlives a session, and the software session's
`laguna-hyprland-session` imports its values (`LIBGL_ALWAYS_SOFTWARE`,
`GBM_ALWAYS_SOFTWARE`, `MESA_LOADER_DRIVER_OVERRIDE`, `QT_QUICK_BACKEND`,
`EGL_PLATFORM=gbm`, ...) there. So after a switch, D-Bus and systemd
activated apps (Nautilus, Loupe, the portals) started with a mix of both
sessions. It unsets the software values and imports this session's
renderer variables, as `sync_activation_env` does in its pvr-volcanic
mode. A standalone D-Bus daemon gets the same through
`dbus-update-activation-environment`. The way back is the software
session's own sync (device-rango, which also clears `QSG_RHI_BACKEND`).

# Binaries of the 0.1.0-6.4 payload

Release 0.1.0-6.4 (M2) is the 0.1.0-6 payload with the functional
preflight of this repository (`payload/gpu-check`, `payload/preflight`,
`payload/HOST-SHA256SUMS`: the GPU driver is checked by what it reports,
not by a pin to one powervr.ko build) and a Vulkan ICD that is 0.1.0-6's
plus one fix. It was built with this PKGBUILD from a
`profile-input.tar.gz` (sha256
`b66d042995895d1a99fe6b857866bc807a27a644d920a3be84285e52d58ffe05`), made by rango-integration
`ops/gpu/session-pkg/make-variant.py` with `--icd` from the preflight
input `889e44818d0e3a7f0d294e9090eef177a70ba9b183f77697274593ce043acc70` (0.1.0-6's input with `--add gpu-check=`
and `--payload` for `preflight` and `HOST-SHA256SUMS`).

| Payload file | sha256 | Source |
| --- | --- | --- |
| `gpu-check` | `763d3213f89a5e5a89fb93d14dc7fad0b789cb5524a712fffeb4d94b2dcf01ce` | this repository, `payload/gpu-check` |
| `preflight` | `026d550a4c59911b28567f0ce2728211883939fd316ac656557aac3bb82dffe9` | this repository, `payload/preflight` |
| `lib/libvulkan_powervr_mesa.so` | `62a719a36ce800cdea09309112ce3c956dd96ce2dde0e66859c250b18a6dd371` | DominicBoettger/mesa `rango-wip/pvr-release-6-churn` 7824260a10d, see below |

The ICD branch is 0.1.0-6's ICD source 6737e1d86af plus one commit,
7824260a10d "pvr: map each memory object once and bind views of the
mapping" (R-048): each VkDeviceMemory is mapped into the GPU VM once, at
its first bind, and buffers and images bound to it get views of that
mapping. Before, every bind mapped the bound range and every destroy
unmapped it, so a compositor that uploads a shm client per frame mapped
and unmapped the upload size per frame on its render thread. On the
drm-shim the upload frames go from 5.13 MiB VM_MAP and 5.10 MiB
VM_UNMAP to 0.03 MiB and none (rango-integration
`ops/gpu/r048/rtds/RESULTS.md`). On the device (hub run rt-fix-1, arm
MI, with gpu-prep 0.1.0-3.3) Hyprland's RT thread had no burst of 20 ms
or more, at 60 and at 120 Hz. It is built with the tested-ICD recipe,
from a `git archive` of 7824260a10d; the same recipe gives 0.1.0-6's
`35c3f523…` from 6737e1d86af.

# Binaries of the 0.1.0-6 payload

Release 0.1.0-6 is the 0.1.0-5 payload with the session marker above
(`run-session` and `run-unlayered` of this repository) and a new Vulkan
ICD. Everything else is unchanged, including the pin to the powervr.ko of
gpu-prep 0.1.0-3. It was built with this PKGBUILD from a
`profile-input.tar.gz` (sha256
`9cc280d0c33f69b05aed66c5a0e8a104feaf1ab88a73ae246c81836a38723ba1`), made by rango-integration
`ops/gpu/session-pkg/make-variant.py` from 0.1.0-5's input (`5fe62032…`)
with `--icd`, `--run-session` and `--payload run-unlayered=`.

| Payload file | sha256 | Source |
| --- | --- | --- |
| `run-session` | `eece3f30c2a559efe8a060d45f08fca0be25bd5ab193842f9aba1290b48d416a` | this repository, `payload/run-session` |
| `run-unlayered` | `db0f86540972b8e059d01b88795099fa59d281d76c2ebf95e71c8b3e3b7b891e` | this repository, `payload/run-unlayered` |
| `lib/libvulkan_powervr_mesa.so` | `35c3f52300ceee7d3bfc98607a914ea10e1f1de9ae3e18621d5784333194ad06` | DominicBoettger/mesa `rango-wip/pvr-release-6-candidate` 6737e1d86af, see below |

The ICD branch is 0.1.0-5's ICD source 8b44a70e plus, in this order:
1. 75605879ea6, 52d3868d508, 14d8a58c32a: texture and image queries
   read the Volcanic image state; mip level counts (R-046; hub runs
   r040-fix-1/-2, r046-3 PASS);
2. 54bc6393c79 "pco: fetch texels through the point sampler, also for
   combined samplers" (R-054);
3. e74ef6082fa "pvr/volcanic: bind compute images and samplers by
   texture state index" and 8484cb63e7e "pco/volcanic: pack and unpack
   every channel in compute shaders too" (R-040, R-063; r046-3 PASS);
4. e0e601acf00, 2e1d6c7e030: vkDestroyDevice releases device memory and
   buffer objects the application leaked, with one warning line each
   (R-049);
5. 8a3b454e80b, 3fd49a57709, e625d303b50, 6737e1d86af: Laguna
   depth/stencil forms: tile memory when no ZLS is needed, a warning line
   that names a form Laguna cannot pack before the device is lost, X8D24
   packed as a shared D24S8, the SPM colour path for any depth/stencil
   attachment (R-061). Hub run r061-1: the warning line names
   Chromium's form (S8_UINT, 4x, stencil store) before the device is
   lost; D24S8 1x is checked on the device in release-3.

Offline, the ICD matches 0.1.0-5's PCO output for every release shader
except the fixed ones (rango-integration ops/gpu r049 PCO compare,
PASS), and GTK's GSK renders the same 40 of 40 scenes. It is built with
the tested-ICD recipe below, from a `git archive` of 6737e1d86af, and
carries no diagnostics.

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
