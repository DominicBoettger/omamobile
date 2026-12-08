<!-- SPDX-License-Identifier: MIT -->
# Binaries of the tested 0.1.0-3.12 payload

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

## Test build 0.1.0-3.27 (oma-gpu, not a release)

As 3.12, with the loaded powervr note pinned to
`eb0f12a69515635a810f6e4fac48bcb5dad667d4ee93708942a91df7574420e6` (the gpu-prep 0.1.0-2.7 module) and the ICD of test
build 3.21, `lib/libvulkan_powervr_mesa.so`
`472ed6c6c9b80ea133ee1fae27703e034fc1abe50b51d3dbfb3955e4b46467d8` (DominicBoettger/mesa `rango-wip/pvr-reset-test`
3d1b80a1: the tested da2f752a plus "report a refused job submission as a
lost device" abb9151b, "signal the points of a submit refused with a lost
device" 661cd194, and the fragment-job log 60681e0c/3d1b80a1, which stays
off unless `RANGO_DIAG_FRAG` or `/run/rango-diag/frag` is set). The binary
is taken unchanged from the signed 3.21 package. No null-pipeline guard
and no vertex-input change, so Omaphone still triggers its guilty reset
(hub bundle 20261208-gpu-icd-reset-2). Profile input
`88aff2824ce58dbcd97ebb75b27c92016a5d540754c7cecc77b6b44b902ba941`; package
`2636f9cb7c2f945f6cf1cf7297a5d866f82c9d6aabc9ae7a2734cb1deac798b7` (SOURCE_DATE_EPOCH 1796694723, `.pkg.tar.zst`).
