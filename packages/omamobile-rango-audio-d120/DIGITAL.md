# Rango v21b silent Stage A

Pair 0.1.2-23 with d120 0.1.4-23 only. Keep the held preload and
release the one-shot test separately after the cold boot review.
The card publishes only zeros. AMP stays disabled, including while
GLOBAL is asserted. No tone or normal playback is supported.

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
