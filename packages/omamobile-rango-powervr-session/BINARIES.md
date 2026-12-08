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

## Test build 0.1.0-3.23 (oma-gpu, not a release)

As 3.12 (loaded powervr note unchanged: the tested gpu-prep 0.1.0-2.5
module), with the ICD `lib/libvulkan_powervr_mesa.so`
`e700a1295e1f1639b72443c88a8cdaf9ef03d3191d65d75ebad3542062a33a55` built from DominicBoettger/mesa
`rango-wip/pvr-null-pipeline-draw-2` 965512a2: the tested ICD da2f752a plus
one commit that drops draws without a bound graphics pipeline (warns once:
"pvr: draw without a bound graphics pipeline dropped"). Built like the
tested ICD (ALARM image c63e3593, release, prefix /opt/pvr-volcanic, path
/out/d120-pvr-submit-timing); the same recipe rebuilds da2f752a to
`407b6f54…` byte for byte. Profile input `8710c8c8efbe46e996a46b47c76a3e4a64c35dc330512cc0737827dbf80541fe`; package
`435930b84b104c566969ea7c73aa8ff09089cdc90dcb09fef6430716bdcfa63c` (SOURCE_DATE_EPOCH 1796694723, `.pkg.tar.zst`).
