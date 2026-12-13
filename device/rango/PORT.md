<!-- SPDX-License-Identifier: MIT -->
# Pixel 10 Pro Fold (rango) port

The Pixel 10 Pro Fold uses Laguna (Tensor G5). A development phone boots
Linux from slot B with a persistent userspace. This record tracks the
working combination and the parts that still need integration. It adds
no install target. Do not select the Pixel 10 Pro XL (mustang) descriptor
for the Fold.

## Evidence from the development phone

The observations below apply to the development builds. A build from
the current Omamobile release branches still needs its own device run.

| Area | Observed | Still to check |
| --- | --- | --- |
| Boot | The K2 kernel returned to the installed system after a normal reboot. The phone ended locked, with stay-awake off. | Fresh install, rollback and recovery with the proposed upstream packages. |
| Graphics | The 7.9 session selected PowerVR. All seven Hyprland driver mappings matched the installed ICD. Ten applications launched, gained focus and produced distinct frames. | Repeat across both displays and suspend on the submitted build. A launcher decision alone cannot establish hardware rendering. |
| Vulkan | All 4,177 D24S8 group cases passed. The separate 1,658-case list had 525 passes, 40 failures and 1,093 skips. No previous pass regressed. | The failures are multisample resolves. Keep skips separate. These overlapping lists do not establish conformance. |
| Daily audio | The limited PipeWire path passed the playback and microphone loop test. After diagnostic testing, the daily pair was restored and both PCM endpoints were closed at idle. | Recheck routing and channel assignment on the submitted build. |
| Speaker DSP | Both CS35L43s completed a silent cold start. Each matched 20,360 bytes of program memory and its own calibration on two reads. The outputs stayed off. | Active protection during playback, paired shutdown and recovery under load. Keep the diagnostic driver out of the default profile. |

## Integration order

1. Land the shared Laguna dependencies in linux-omamobile. The mailbox
   controller serves the power manager and the always-on processor.
   Clock and power management feed both display and graphics. Keep the
   Fold board description separate from shared SoC support.
2. Bring up the board, slot checks, storage guard, USB, recovery, power,
   both panels, touch and hinge handling. Keep unproven nodes disabled.
   Prove the recovery path before making a new configuration persistent.
3. Pair the PowerVR kernel and userspace interfaces. The development
   stack uses three additional GPU heaps and six private capability IDs.
   Preserve software fallback and verify the actual compositor mappings.
4. Stage the audio card and microphone path independently of protected
   speaker playback. Keep firmware and per-device calibration out of git.
   Report a failed DSP check separately from a successful rollback.
5. Track radio, Wi-Fi, Bluetooth, cameras, sensors, charging and suspend
   separately. Require a reproducible build and device evidence for each
   support claim. Leave unsupported features out of the release matrix.

The starting points are the [FreeSilicon kernel](https://github.com/freesilicon/linux-omamobile/tree/95add9f147f213bfa8ee793bed3a1c9ec059b450),
[device work](https://github.com/freesilicon/omamobile) and
[Volcanic driver](https://github.com/freesilicon/mesa).
Keep imported work attributed to its original authors. The integration
targets are the Omamobile kernel and this repository, following
[the contribution guide](../../CONTRIBUTING.md#6-submitting-changes).
