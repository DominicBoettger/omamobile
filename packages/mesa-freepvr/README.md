<!-- SPDX-License-Identifier: MIT -->
# mesa-freepvr (Omamobile PowerVR Volcanic build)

Arch Linux ARM `PKGBUILD` packaging FreeSilicon's PowerVR Volcanic Mesa fork
(`https://github.com/freesilicon/mesa`) for **Pixel 10 (`DXT-48-1536`, Tensor G5)**
and **Pixel 11 (`CXTP-48-1536`, Tensor G6)**.

## Why a Separate Pinned-Commit Package

- `packages/mesa` tracks upstream Mesa `26.2.4` with small Mali Panfrost/PanVK
  backport `.patch` files for Pixel 6/7/9a.
- PowerVR Volcanic (`pvr` + `pco` + `csbgen/volcanic`) is a large active driver
  branch on `freesilicon/mesa`. Maintaining it in `omamobile` as a pinned git
  `#commit=...` `PKGBUILD` gives Pixel 10/11 users reproducible `pacman`
  packages (`mesa-freepvr`, `vulkan-freepvr`, `vulkan-mesa-implicit-layers-freepvr`)
  without duplicating raw `.patch` files.

## Pinned Source

- Repository: `https://github.com/freesilicon/mesa`
- Branch: `feat/pvr-volcanic-dxt-48-1536`
- Pinned commit: `d3de04baaea2db624dc51acc9a12dce4ef32bece`

## Building on `aarch64` Arch Linux

```bash
cd packages/mesa-freepvr
makepkg -sf
```

## Validation Scope

Offline syntax and PKGBUILD metadata validation (`packages/mesa-freepvr/test/all`
and `tests/packages mesa-freepvr`) pass. An `aarch64` `makepkg` build and live
phone package install were not executed in this PR.
