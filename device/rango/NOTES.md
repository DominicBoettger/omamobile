<!-- SPDX-License-Identifier: MIT -->
# Pixel 10 Pro Fold (rango) bring-up notes

Rango uses the Tensor G5 (Laguna) SoC. The live stock device tree
identifies the board as `google,lga-rango` and the SoC as `google,lga`.
The cover panel is 1080 × 2364 and the inner panel is 2152 × 2076 in
the Linux KMS orientation. The board has a Hall sensor for lid state
and a PowerVR DXT-48-1536 GPU.

## Experimental Linux boot

A guarded slot B build started Arch Linux ARM from an ext4 root on
`userdata`. USB recovery and return to the guarded native Linux boot
were exercised. The measured kernel release was
`7.3.0-rc6-omamobile-push1-rango-pcieclass-fdba4580451c-u1-d120`.
An earlier stock capture marked slot A unbootable and reported an
older bootloader there. Slot A recovery was not established.

The tested software desktop was Hyprland with Mesa llvmpipe. On the
experimental kernel, explicit PowerVR preparation and a separate
SDDM session started Hyprland with Zink and Quickshell with Vulkan.
The ordinary watchdog and lock operated in that session. The
software desktop started again after returning to the stock session.
The operator supplied the GPU firmware for each preparation.

## Display results

Separate tests on the physical panels ran the full-damage
shared-memory scroll workload for 300 seconds before a 30-second
scoring window. These measurements used the experimental PowerVR
stack, with no fixed GPU minimum.

| Panel | Physical refresh | Scored presentation slots | Flip errors |
| --- | ---: | ---: | ---: |
| Inner | 120.028 Hz | 3600 / 3600 | 0 |
| Cover | 119.897 Hz | 3597 / 3600 | 0 |

The cover test selected the cover panel while the hinge remained
open. A separate cover DPMS off/on cycle resumed at 119.890 Hz and
scored 3598 / 3600. One earlier inner test using demand-based GPU
frequency scaling scored 2076 / 3600. Its CPU upload had a longer
timing tail.

Physical fold transitions in one compositor session, system
suspend/resume and the unlocked regular SDDM session at 120 Hz
still require qualification. Modem service was outside these tests.

## Integration dependencies

The experimental results depend on the Laguna board and display
support, the PowerVR and GPU power-state drivers, and the paired
Mesa Volcanic and Zink builds. The experimental userspace also
includes a cached staging source for the shared-memory workload.
These dependencies need separate source review. No installation
descriptor or firmware is part of these notes.
