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

## Test build 0.1.0-3.20 (oma-gpu, not a release)

Same binaries as 3.12. Only `payload/HOST-SHA256SUMS` changes: the loaded
powervr build-id note is pinned to `aabebe8d30cecd91eda8482a4191044cade8dd1830f84b024197569f68ebc64a`,
the module of omamobile-rango-gpu-prep 0.1.0-2.6 (`rango-wip/gpu-reset-fault`),
so the session starts on that module for the reset-fault measurement; on
the tested module (`bc149135…`) its preflight refuses, as intended.
Profile input `c84460ce4f6e3dc94c2834f9fae3afdecb9c541e67c93ba99f3cb63125ef3482`, made from the 3.12 input
with rango-integration `ops/gpu/session-pkg/make-variant.py`; package
`bd29bf00d5af40ebb1a0fdaa618574627ea760f623acea148c067a65ef1b7ae5` (SOURCE_DATE_EPOCH 1796694723, `.pkg.tar.zst`).
3.12 stays the tested release; the measurement run reinstalls it.
