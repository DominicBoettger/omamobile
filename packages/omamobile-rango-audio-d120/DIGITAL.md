# Rango v22 B amplifier probe

Pair 0.1.2-24 with d120 0.1.4-24 only. Held cold boot.
Use only with the separately reviewed controller and an explicit B release.
The card publishes immutable zeros only on EP1. Capture is absent.
A zero input cannot rule out a physical transient when switching outputs.

After both GLOBAL transitions and lock, require RUNNING, CLOCK_OK and EN
on both sides, gain 1 and PCM 817. The pair guard covers the existing
route and excludes simultaneous control changes. One amplifier attempt
per side. No dwell. Read the named voltage, current and input maxima
before, during and after as raw data only. No scaling, freshness or
limiter activity is inferred.

Use one non-renewable 55 ms cutoff from before PUP. Allow 30 ms through
confirmation, then 10 ms from the first output attempt, leaving 15 ms
for PAUSE, PDN and verification. Both enable writes must return before
4.5 ms. Stop measuring before 8.5 ms. Clear both unconditionally on
any attempt, require both off by 10 ms. PAUSE before PDN on clean
shutdown. No retry. HOLD even on success. A fired cutoff latches the
reset until reboot. Software checks do not bound blocked SPI, scheduling
or GPIO response. This package cannot generate a tone.
