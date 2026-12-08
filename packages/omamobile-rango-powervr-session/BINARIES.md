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

## Planned for the next release (above 0.1.0-3.27; oma-gpu, 2026-12-08)

The next real release must sort above every test build (0.1.0-3.20 to
3.27), for example 0.1.0-4. Its ICD takes, on top of the tested da2f752a:
- DominicBoettger/mesa 965512a2 "pvr/volcanic: drop draws without a bound
  graphics pipeline" (branch `rango-wip/pvr-null-pipeline-draw-2`), tested
  in 0.1.0-3.23 by hub run 20261208-gpu-guard-1 (PASS: Omaphone on PowerVR
  without its guilty geometry reset). Prose: rango-integration
  GPU-SOURCE-MAP.md, "null-pipeline draw guard".
Not yet decided: the vertex-input limit and coefficient count (R-038,
`rango-wip/pvr-vs-input-size-2` 9fc451c3, in test build 0.1.0-3.26 for hub
bundle 20261208-gpu-vtxin-1, not yet run) and the reset handling (kernel
gpu-prep 2.7, run reset-fault-2).
