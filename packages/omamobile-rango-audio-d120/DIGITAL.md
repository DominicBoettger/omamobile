# Stage A v19 with the reset cutoff, offline build

Pair 0.1.2-19 with 0.1.4-19 only. Built for review and signing; a device
run needs its own reviewed bundle and t6's word.

Before PUP the codec arms an independent cutoff on the shared reset line
with a fixed deadline 20 ms after the trial start, which covers the 10 ms
transition and the verified paired shutdown and is never extended.
Disarm only after both sides were verified off and paused without error
before the deadline; every other outcome, a sleep transition, a clock stop
or a remove drives the line low from a dedicated worker. Once fired, the
cutoff stays latched until reboot. The 20 ms is a model budget (ideal
6.912 + 5.760 ms); there is no physical timing claim yet. AMP stays disabled.
