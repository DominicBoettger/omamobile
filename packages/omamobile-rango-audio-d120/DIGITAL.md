# TEST ONLY. No AMP enable. Interrupt PLAY and measure the next start. Never install for daily use.

The following describes the underlying production driver.

# Rango protected daily speaker modules (D1)

Pair d120 0.1.6-7.1 with 0.1.5-7.1 only. Built by `build-zero` from the Linux
revision pinned there, for the d120 release. Install into
`updates/` for that release; never replace a running module.

* snd-soc-cs35l43: both speakers start as one guarded daily stream at
  the clock point within a 30 ms start deadline; a 20 ms pair
  sample renews an independent 100 ms reset cutoff while the AMPs are
  on; every fault latches the reset until reboot. Gain 6 and PCM 817
  stay the read-only ceiling. The test window, tone and protection
  monitor of 0.1.4-32 are gone; `protection` is a read-only status that
  refuses while a daily stream runs.
* snd-soc-lga-aoc: the daily card without diagnostic runs, records or
  tone. It reports EP1 consumption and publication per stream to the
  codec and keeps every unconfirmed AoC obligation owed (no suspend,
  no restart) until its reply confirms it.
* spi18-enable: unchanged.

Not shown by this build: that the protection limits anything, or the
physical shutdown time of the reset cutoff.
