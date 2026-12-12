# Rango daily audio

Host staging only. The package does not enable its unit automatically.
The original d120 installation lacks the amplifier DT, and B1 lacks both
the AMP interlock and the codec limits. Do not deploy that combination.

## Release inputs

* The device package loads snd-soc-lga-aoc via modules-load.d before
  multi-user.target. Supply the interlocked driver in the kernel release.
  Its read-only amp_interlock=Y means that AMP Enable Switch records a
  request. The driver must apply it only after TDM0 starts and release
  GLOBAL_EN before clocks stop on every exit including XRUN and suspend.
  Boot and UCM both check that flag. Keep tdm0_amps=Y, audio_playback1
  (media EP1) and audio_capture0 (primary input).
* Supply snd-soc-cs35l43 with read-only max_gain and max_pcm. It must
  bound reset values and all control writes including alsactl restores,
  forbid DSP preload and enforce ASPRX1 bypass. ALSA restore remains
  enabled. No card isolation rules or saved-state edits are installed.
* Use the Rango M4 DT with two cs35l43 children on SPI18 and 4000 mA
  boost limits, plus the AoC overlay. For disabled SPI18 include the
  late-enable module. With an enabled controller no helper is needed.
  cs35l43-id is a diagnostic driver that competes for the same devices.
  Keep it out. Include snd-soc-wm-adsp, cs_dsp and ALSA dependencies.
* For external d120 builds, run the following in this directory on the
  host with reviewed module paths and a new staging root.

      ./stage-d120 NEW_ROOT CARD.ko CODEC.ko SPI18.ko

  This validates names, vermagic and required parameter names. It cannot
  prove driver behavior. Include the resulting updates tree in the kernel
  bundle, run depmod for that release in the target root, and verify
  modinfo resolves each module to the intended copy before boot. Check
  for stale initramfs copies. Never replace a live module.
* Provision the pinned private AoC firmware separately via the existing
  firmware loader, including the Bluetooth prerequisites for AoC startup.
  Keep a single owner of the load/start pair. The service checks GSA,
  firmware digest, both bound codecs and the card parameters before
  writing. A failed firmware start requires a new boot.

## Build and verification

Run `test/all` in the package directory. Install alsa-utils and
alsa-ucm-conf on the test host for the virtual-card parser test.
The no-soundcard diagnostic from alsaucm is expected. Use the repository
ALARM builder for the unsigned package. The package contains userspace
only so a kernel update cannot silently inherit mismatched modules.

The build reads `limits` once for both the module options and UCM levels.
Media uses gain 1, receiver uses the ceiling (6), both use PCM 817.
For unattended tests build with max_gain=1 in a separate source copy,
so even restored routes and the receiver are limited to gain 1. Restrict
playback to the approved short peak −20 dBFS test signal and suppress
other streams in the executor's test session. The hardware cap alone
does not limit program material to −20 dBFS.

HiFi selects Speaker over Earpiece on the same stereo PCM. The receiver
listens to slot 0 only. Mic uses mask 7. WirePlumber uses software volume,
48 kHz S16LE and four 10 ms periods. The session priorities target a
fresh session. Explicit user choices and saved defaults can override them.

The "Voice Call" verb ranks below HiFi and is never the default; a call
client selects it. It offers only Earpiece and Mic on the same PCM. The
earpiece follows stock's handset path with the left amplifier alone at
the ceiling (stock uses gain 10 in calls) and the right one off. The
cellular call's own audio runs between the AoC and the modem and is not
routed by this verb.

## Executor handoff

1. Read-only, low risk. Check release inputs, signatures and hashes,
   firmware resolution, rollback bundle, absence of diagnostic rules
   and other AoC starters. Stop on any mismatch.
2. Boot change, high risk, separate release approval required. The
   executor's bundle must enable omamobile-rango-audio.service for
   the approved boot. Require one successful start, both SPI bindings,
   HiFi, Speaker and Mic on hw:lgaaocaudio,0, no IRQ storm, and idle
   amps powered down. Check WirePlumber defaults with wpctl status.
3. Acoustic check, high risk. Only after kernel sequencing and cap tests
   pass, verify a quiet PipeWire loopback with the approved signal and
   no retained recording. Check both gains, PCM levels and slots before
   and after moving the slider. Stop on a wrong route, missing data,
   PLL unlock with GLOBAL_EN, unexpected audio or an exceeded limit.
4. Recovery, high risk. Stop streams, disable the unit for the next boot
   and restore the prior matched kernel, DT, module tree, package and
   firmware setup through the executor's approved rollback. Do not
   unload the running stack or restart AoC. Confirm the prior baseline.

## Daily playback timing

We chose eight 480-frame playback periods and 960 frames of headroom
for Rango. Capture keeps the reference geometry of four periods.
The playback buffer occupies 15,360 bytes of the 16,384-byte EP1 ring.
At a 1,024-frame quantum the initial silence and first write need
2 × 1,024 + 960 = 3,008 frames. This leaves 832 frames free. The old
six-period buffer was 128 frames short in this scenario.

This package sets daemon-wide policy on Rango. Every client shares
a maximum quantum of 1,024 frames (21.33 ms at 48 kHz). Smaller
quanta remain possible. A 32 kHz graph could require 1,536 device
frames per quantum. To avoid that conversion we set the default and
allowed rate to 48 kHz and run pw-metadata at daemon startup to set
clock.force-rate on the settings object. This metadata is mutable.
Check the active rate and quantum before accepting a test result.

Install 0.1.1-1 together with d120 0.1.3-2. The modules match the
quiet 0.1.3-1 build that deferred EP1 writes and required whole
playback periods. Reboot before using the new limits. The speaker
route still selects gain 1 on both sides. Earpiece selects gain 6
on the left only. Both use ASPRX1 bypass without DSP protection.
The daily ceiling expresses device policy. It does not establish
safe listening levels or thermal protection. Check idle first and
require a separate decision before each attended listening step.
