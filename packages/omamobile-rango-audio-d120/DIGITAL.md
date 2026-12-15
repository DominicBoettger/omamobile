# Rango protected daily speaker modules (D1)

Pair d120 0.1.6-7 with 0.1.5-7 only. Built by `build-zero` from the Linux
revision pinned there, for the d120 release. Install into
`updates/` for that release; never replace a running module.

* snd-soc-cs35l43 checks both histories before PLAY. A single gate
  covers both cold commands. Only verified common warm history permits
  a warm restart. The 30 ms cutoff starts just before power-up. During
  playback the driver checks both sides every 20 ms and renews the
  cutoff to 100 ms from the beginning of a valid sample. The hardware
  reset latches on a trip. Gain 6 and PCM 817 remain ceilings. The
  speaker path requires gain 1 and PCM 817. The test selector is absent.
* snd-soc-lga-aoc: the daily card without diagnostic runs, records or
  tone. It reports EP1 consumption and publication per stream to the
  codec and keeps every unconfirmed AoC obligation owed (no suspend,
  no restart) until its reply confirms it.
* spi18-enable: unchanged.

Not shown by this build: that the protection limits anything, or the
physical shutdown time of the reset cutoff.

## Host checks

Run `test/all /path/to/linux-omamobile` from this directory. The kernel
repository must contain the commit pinned by `build-zero`. The script
extracts the codec functions to a temporary directory and runs them
under GCC and Clang with ASan and UBSan. It checks cold PLAY serialization,
worker ordering, PAUSE deadlines, interrupted starts, history mismatch
and follow-up PLAY. Timers, scheduling, registers and firmware replies
are simulated. No hardware is accessed. Run the userspace package's
`test/all` separately to check UCM, mixer policy and the module pair.
