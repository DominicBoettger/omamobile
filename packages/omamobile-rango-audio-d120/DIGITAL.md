# Rango single test tone on v21b Stage A

Pair 0.1.2-27 with d120 0.1.4-27 only. Keep the held preload and
release the one-shot test separately after the cold boot review.
The one-shot test plays exactly one fixed tone with AMP enabled; all
other publications are zeros. No normal playback is supported.

Under the pair lock take both ALSA controls and DAPM locks without
waiting, or abort and pause. Verify both routes before arming and
again after successful disarm before releasing the locks. Budget from
the v20 measurement on boot 04a93de6, at a requested 4 MHz SPI rate.

* Before PUP require at least 45 ms remaining on both stream deadlines.
  Arm one fixed reset deadline from the same clock as the 30 ms trial.
  Never extend it. Keep live peak, REF, EINT1/3, GLOBAL, BLOCK, DSP
  health, STS2, EN and XM reads in every sample. Require WAITING before
  each side's own GLOBAL, then stable lock and RUNNING on both.
* At most 8 pairs of 15 reads per chip, plus 12 writes. The measured
  per-side maxima sum to 19.829080 ms over eight pairs. Two requested
  poll sleeps total at most 0.30 ms. Allow 1.2 ms for writes at an
  assumed 100 us each. Remaining margin is 8.67 ms.
* After confirmation, verify both AMP bits clear. Issue PAUSE once
  per side before standby PDN while watching PLL unlock. Settle for
  2–2.2 ms after the second write. Observe at most four pairs in 5 ms,
  with 400–500 us between incomplete pairs. Only RAMPDOWN may wait.
  Require READY on both sides, with no regression. Always attempt
  paired shutdown, including on error. Keep fresh off and latch checks.
* Reserve 15 ms for shutdown. Allow 2.401 ms for the measured read
  envelope, 1.1 ms for PDN sleep, 1.6 ms for writes and allowances,
  0.2 ms for two AMP checks and 5 ms for the sample loop. The initial
  state reads are counted twice. The estimated margin is 4.699 ms.

These estimates cover the clean path. Writes and contention under
GLOBAL have not been measured. IRQ, GPIO, PM, blocked transfers and
scheduler delays have no proven bound. Reset shares a power domain
with SPI. Neither software deadline guarantees physical shutdown time.
No retry, unload, automatic recovery or test of protection under load.

## Diagnostic capture

Release 27 has a separate one-shot capture path. Only an authorized
duplex run may open the internal PDM microphones. Use raw 48 kHz stereo
S16_LE, 480 frames per period and 3840 per buffer. The microphone mask
is 7. The driver erases incoming samples in scratch, zeroes the DMA
span and returns only zeros to ALSA. EP1 carries silence apart from
the single test tone. Start capture first, then playback after observed input progress.
End playback first. Allow 4.5 s from capture prepare until stop entry
and less than 5 s to complete teardown. Expiry requests cleanup without
userspace. Delayed work, suspend and IPC stalls have no hard time bound.

After both handles close, read the platform device's duplex attribute
as root. Each 32-byte record contains four little-endian 64-bit values.
They are the kind, BOOTTIME before the operation and at commit in ns,
and a cumulative byte count. Kinds 1, 2 and 3 denote EP1 consumption,
EP1 publication and discarded PDM input respectively; kind 4 is a
published tone period. The tone attribute next to it holds the watch
and microphone record, readable after both handles close. Treat any fault,
missing evidence or timeout as a stop. These counters do not measure
acoustic latency or confirm physical microphone shutdown.

AP input start allows up to 1000 ms from transmission, bounded by the
original capture deadline. Check reply ID, sequence, type, status and
length for 208, 293, 209 and 204. Keep the short shutdown timeouts.
The command log contains timing and header metadata only. The mic
index identifies the request. A late start cannot authorize playback.

## Single test tone

The card renders one fixed tone in the kernel: 1 kHz stereo at
-20 dBFS peak, 400 ms as four 100 ms blocks with 10 ms ramps, after
3360 zero frames and followed by 960 zero frames. Gain is 1 and the
PCM volume 0 dB, checked live on both sides before arming. A watch
timer independent of SPI and of the pair, card and device locks fires
the reset cutoff on any missed obligation: T0 within 30 ms of arming,
the right AMP write within 4.5 ms of T0, both sides confirmed within
8.5 ms, a fresh pair sample in every fixed 5 ms slot, EP1 consumption
and publication within 20 ms, a microphone delivery within 10 ms, the
first tone period before 60 ms, the tail before 563 ms and both AMP
bits verified clear by 670 ms. The disarm claim must happen before
690 ms. The reset cutoff stays at 700 ms from the pre-PUP sample and is
never extended. Each tone period is checked again right before its
ring write. A fired cutoff latches until reboot.

The microphones run in the same one-shot duplex window. Samples stay
in kernel memory and are erased after analysis. Only block powers at
800, 1000 and 1250 Hz on channel 0 are recorded: channel 1 is data
only. A missing, clipped, silent or late recording reports OPEN, never
PASS. The record does not prove acoustic level, protection behaviour
or physical microphone shutdown.
