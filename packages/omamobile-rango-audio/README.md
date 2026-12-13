# Stage A v19 with reset cutoff

Pair 0.1.2-19 with 0.1.4-19 only. This diagnostic requires separate review,
signing and run approval. The boot service stops at HELD. Playback uses
immutable zeros, with AMP disabled and no capture.

The driver arms a 20 ms reset deadline before the first PUP. Both sides
share the first 10 ms for the transition. Shutdown follows immediately.
The driver checks PAUSE, both outputs and the live fault registers before
disarm. A fault or missed deadline requests reset through a separate GPIO
worker. A fired cutoff latches until reboot. The worker shares a power
domain with SPI. The timing model gives 6.912 ms for the transition and
5.880 ms for shutdown under ideal assumptions. Neither timing nor a
physical reset edge has been verified on this hardware.
