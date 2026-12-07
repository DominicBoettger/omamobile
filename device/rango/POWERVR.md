<!-- SPDX-License-Identifier: MIT -->
# Rango PowerVR desktop bring-up

The tested stack used the dc9x00 display driver with PowerVR DXT-48-1536
rendering. The kernel release was
`7.3.0-rc6-omamobile-push1-rango-pcieclass-fdba4580451c-u1-d120`.
An explicitly selected SDDM session used Hyprland 0.57.0 with Zink
on Mesa 26.2.4 and a separate PowerVR Volcanic Vulkan driver. Quickshell
used Qt's Vulkan renderer. Stock Aquamarine 0.16.0 handled KMS.

[PR #8](https://github.com/freesilicon/omamobile/pull/8) covers the Rango
renderer and fallback selection. [PR #11](https://github.com/freesilicon/omamobile/pull/11)
covers the logical monitor handoff on fold and unfold. The results below
describe a separately tested 120 Hz stack.

## The shared-memory upload path

For the full-damage shared-memory scroll workload, the relevant call
chain was `st_TexSubImage` → `zink_image_subdata` →
`u_default_texture_subdata` → transfer unmap → `zink_transfer_flush_region`
→ `zink_copy_image_buffer`. Volcanic executed the resulting
buffer-to-image copy on the CPU in `exec_buffer_image_copy`. On this
non-coherent platform, reading the write-combined GEM staging mapping
made this copy expensive. A DMA-BUF client with the same viewport and
per-frame damage was a useful control, while the shared-memory client
remained the acceptance workload.

The tested cached path takes a snapshot of the caller's RGBA8 rows in
ordinary cached CPU memory, attached to a dedicated staging
`VkBuffer`. Zink still records `CmdCopyBufferToImage`, tracks the batch
reference and applies the existing layout transitions and barriers.
Volcanic's queue executes the same copy using the CPU snapshot as its
source. It retains destination mapping and synchronization. Destroying
the buffer frees the snapshot after its batch reference is released.
The copy keeps the original destination box, including for partial
updates, and packs only the requested bytes from each input row.

The prototype bounds the snapshot to 8 MiB and checks row and total
sizes, stride, image shape and ownership. Ineligible uploads can use
normal staging before a snapshot is attached. Once attached, the copy
must match the recorded target and shape. A mismatch fails instead of
reading an uninitialized staging source. The bridge between Zink and
Volcanic is private to the pinned driver pair. The session scopes that
path to the compositor and removes Vulkan layer overrides. This is a
CPU upload with a cached source.

## Opt-in preparation and session

The tested preparation tool checks the guarded boot and exact module
builds, then binds the power-state provider and PowerVR after an
explicit invocation. It stages the operator's firmware in RAM for
probe and restores the global firmware search path afterward. The tool
records the attempt for the current boot. A successful repeat
revalidates the live state, and a failed mutation requires a fresh
boot. The alternate session retains the ordinary Hyprland watchdog and
lock. Software remains the default. Firmware comes from the operator's
own device image.

The tested active-demand configuration requested 1094 MHz for 36 ms
after work hints, subject to cooling limits, and returned to the
198 MHz idle minimum. Warm qualification used this setting without
pinning a fixed minimum.

## Device results

The unchanged shared-memory scroll workload ran on both physical
panels in separate trials. The 30-second score followed 300 seconds
of warm-up.

| Panel | Physical TE | Scored presentation slots | Flip errors |
| --- | ---: | ---: | ---: |
| Inner, DSI-2 | 120.028 Hz | 3600 / 3600 | 0 |
| Cover, DSI-1 | 119.897 Hz | 3597 / 3600 | 0 |

The cover was selected in software with the hinge open. In a separate
cover DPMS cycle the active panel resumed at 119.890 Hz and scored
3598 / 3600. A strided 520 × 538 partial upload on the cached branch
changed the expected 1,066,728 sampled screen pixels and preserved
1,810,860 surrounding pixels. The installed SDDM entry started with
PowerVR and normal locking. The software entry worked again on return.

An earlier demand-only trial scored 2076 / 3600 on the inner panel.
It had a longer on-CPU copy tail, with the cause still open. The
warm results establish per-panel feasibility. Physical folding in
one compositor session, system suspend and resume, and 120 Hz in the
unlocked regular SDDM session still require device qualification.
