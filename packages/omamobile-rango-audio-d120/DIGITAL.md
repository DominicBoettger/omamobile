# Rango armed test window per stream

Pair 0.1.2-32 with d120 0.1.4-32 only. Keep the held preload. Every
stream on the speaker route stays silent unless it was armed while it
already ran: write `timing <generation>` or `tone <generation>` to the
codec's `window` attribute, using the generation the attribute shows.
The generation is random per boot. Reading has no effect. One
generation gets one arm, a DAPM power-down drops it, and the clock
work consumes it. The arm is refused unless both clock works are still
due more than 200 ms ahead, both sides are idle at gain 1 and 0 dB,
EP1 and microphone input show fresh progress and the capture runs past
the latest end of the window. Each side's clock work is queued by an
absolute BOOTTIME timer 3 s after its TDM clock started, not by a
timer-wheel delay; a clock work more than 50 ms late still opens no
window. The capture pump polls the microphone ring every 0.5 to 1 ms
instead of waiting on the AoC's shared queue, so its progress steps stay
well below the tone watch's 10 ms. At most 16 windows open per boot, at
least 2 s apart. A
timing window only checks the TDM setup, without PLAY or power. A tone
window plays exactly one fixed tone with AMP enabled; all other
publications are zeros. No normal playback is supported. Gain 1 and
PCM 817 only, until independent protection evidence exists.

The AoC playback level is taken once per stream. Switch and volume
puts fail with -EBUSY from the stream setup until its sink is idle
again. START requires the level unmuted at 1000 and confirmed by the
complete OUT_SET_PARAM 209 reply; a stale or short reply fails.
Opening and starting the PCM needs no CAP_SYS_ADMIN; the records stay
root-only.

The PDN power-down follows the stock driver: clear PDN_DONE after the
PDN patch, expect it clear before GLOBAL goes off and set 1 ms after.
A stale or missing PDN_DONE is an unverified shutdown: the reset
cutoff latches until reboot.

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

## Diagnostic capture and runs

One run is one playback and one capture stream. A run starts only at
the first open after `arm <n>` was written to the platform device's
`run` attribute (root), n being the next run number, within 2 s and
only while the card is idle with nothing open; that open resets only
the run's own records. Any other open is a probe, such as PipeWire's
and WirePlumber's when the card registers: prepare, hw_free and close
send no AoC command, START fails with -EPERM, and the last close
returns the card to idle without using a run. A probe that leaves AoC
state behind fails the card. In a run, a second prepare of the capture
before its start (alsa-lib prepares in hw_params, PipeWire again before
its start) returns 0 without an AoC command when the capture still runs
exactly as set up and its time limit is open; any other second capture
prepare, and every one after the start, fails the run and tears the
capture down. The records of a finished run
stay locked until its number is written to the platform device's `run`
attribute; until then a new open fails with -EBUSY. A run that leaves
an error, a shutdown obligation or a truncated trace fails the card
until reboot. Only an authorized duplex run may open the internal PDM
microphones. Use raw 48 kHz stereo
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
published tone period, kinds 5 and 6 the open and close of a stream of
the run (count 0 playback, 1 capture). The tone attribute next to it holds the watch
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
