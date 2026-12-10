# quickshell (Rango fork of Omarchy's package)

Omarchy's quickshell recipe plus one patch,
`0001-wayland-buffer-free-Vulkan-dmabuf-textures-after-frames-in-flight.patch`:
the shell freed a Vulkan dmabuf texture while a submitted frame still
read it, and the GPU faulted (rango-integration soak-diag-3, R-082). The
patch frees it after the frames in flight, as QRhi does. Upstream
submission is a draft for Dob.

## Versions
- `0.3.2.r7.g2b4501a-15.1`: Omarchy's -15 plus the patch. Soak-tested
  (soak-qs-1, 3600 s, no fault).
- `0.3.2.r7.g2b4501a-15.2`: 15.1 plus exact versions for the Qt modules
  whose private API the binary uses (`qt6-base`, `qt6-declarative`,
  `qt6-wayland` `=6.12.1`). A Qt update without a rebuild then stops
  pacman visibly instead of breaking the shell. Rebuild and re-pin on
  every Qt bump and every Omarchy quickshell bump.

## Reproducibility: the GNU build ID differs between builds
Built in the ALARM image `oma-qs-build:c63e-qt6121` in `/src/quickshell`
with `SOURCE_DATE_EPOCH=1796861667`. Code and every loaded section of
`/usr/bin/quickshell` are equal in every build (15.1, two builds of 15.2).
Only the 20-byte GNU build ID can differ, so the packages differ too.

Cause, found with two unstripped builds: only `.debug_info` and
`.debug_loclists` differ, and only from `colorquantizer.cpp.o`. Its
preprocessed source and the precompiled header (`qs-pchset-large`) are
identical in both build trees, yet GCC 16.1.1's var-tracking location
lists differ; compiled without the PCH, both trees give identical
assembly. The linker hashes the debug info into the build ID; makepkg
strips the debug info afterwards. This is compiler nondeterminism when a
PCH is loaded, not part of the recipe; the recipe stays unchanged.

So compare builds by the binary with the build ID bytes zeroed, not by the
package hash. The 15.2 package installed on Rango (rango-integration
m3b-install-1, package `3646e6b2…`) is the build whose binary is
byte-identical to soak-tested 15.1 (`8e4bf448…`).
