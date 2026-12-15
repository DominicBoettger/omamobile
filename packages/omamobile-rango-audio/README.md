# TEST ONLY. No AMP enable. Never install for daily use.

This build interrupts starts at a selected boundary. Cold interruptions
precede GLOBAL. Warm interruptions occur after verified GLOBAL with AMP
disabled. A successful follow-up stops after the confirmation and route
checks without enabling an AMP. The production behavior described below
applies only up to the test boundary.

# Rango protected daily speakers (D1)

Pair 0.1.5-7.3 with d120 0.1.6-7.3 only. Gain 6 and PCM 817 stay the ceiling
and media plays at gain 1 until the speaker protection is shown to act;
this package raises nothing.

## Boot

The unit runs once per boot (`/run/omamobile-rango-audio.attempted`). It
checks the board, the AoC and codec DT, the pinned AoC firmware digest,
the card parameters (amp_interlock, tdm0_amps, audio_playback1,
audio_capture0) and the codec caps, all with the AoC offline. Then
`rango-protect` preloads the speaker DSP with the local calibration during
SPI18 enumeration, both codecs must bind, and the AoC firmware is loaded
and started once. The verdict is the last line: `AUDIO_BOOT=ONLINE` once
all four AoC services and both PCMs exist, otherwise
`AUDIO_BOOT=STOP step=<step> rc=<rc>`. No reload, unload or retry; a
failed start needs a new boot.

## Playback

Any client may play through UCM HiFi/Speaker (`hw:lgaaocaudio,0`, 48 kHz
S16_LE); PipeWire and WirePlumber use the policy of this package. The
speaker route uses DSP TX5 on each side; AMP Enable is a request on the
interlocked card, never a power write.

With both speakers requested, the driver first checks that the AoC
consumes data from this stream. Only advances dated at or after both clock edges count. It requires three or more advances less
than 20 ms apart, spanning at least 15 ms and consuming at least 15 ms
of audio after the first advance. The driver binds the EP1 epoch and
rechecks progress before PLAY. Without steady progress by the one-second
deadline the driver refuses the start before PLAY.

EP1 progress cannot establish TDM clock lock. A FIFO reader samples
the independent AoC read counter while the PCM lock may be held by a
stopping task. The driver dates advances conservatively to the previous
observation. Data exhaustion cannot authorize a start or a renewal.

The driver checks both histories with both outputs off. A cold start
requires READY with last command zero. One gate covers both cold PLAY
writes. The driver reserves 10 ms of EP1 read freshness before L and
checks the 20 ms limit again before R. Both mailboxes must answer
WAITING with last command PLAY before loading the media deltas.

Warm starts require both media deltas and READY with last command PAUSE.
The driver arms the cutoff and verifies both GLOBAL enables and PLL
locks with AMPs off before sending warm PLAY. A stop can interrupt
between the writes. PAUSE goes only to sides that played. Both sides
must reach READY. Power-down and fault checks precede reuse. A failed
verification blocks playback. Do not retry a faulted pair.

The 30 ms start deadline starts before power-up. It includes warm PLAY,
strict RUNNING, PLL lock, DSP EN and CLOCK_OK confirmation, both AMP
writes and first renewal. FIFO priority stays below the reset worker.
The previous -6 build took 75–85 ms from trigger to stream on in 15 silent
runs. Client frames consumed during startup can be lost.

While the AMPs are on, a guard samples both sides every 20 ms (enables,
state, clock, sticky faults, levels, routes, EP1 progress) and renews an
independent reset cutoff to 100 ms. Any failed or missing sample trips the
cutoff: both codecs are held in reset until the next boot.

For an armed pair the first controlled stop ends renewals under the gate
and shortens the deadline to the earlier of the existing deadline and
30 ms from halt. Time waiting to acquire the gate is separate. The FIFO
worker waits for any in-flight guard sample, disables both AMPs, checks
PAUSE while GLOBAL remains on, and verifies power-down with PDN_DONE
before disarming. A fault or removal during playback trips the cutoff.
System sleep is refused while a stream or its cleanup is pending.

There is no earpiece yet: its first start on the phone failed the digital
check and left the speakers off until the next boot. The codec refuses
`L Earpiece Switch` on and ASPRX1 as a `PCM Source` before any state or
register access, the UCM has no such device, and a left-only request keeps
both AMPs off.

The guard limits give no hardware latency guarantee. A clean cutoff
does not demonstrate thermal or excursion limiting.

## Saved mixer state

alsactl would write the card's controls from `/var/lib/alsa/asound.state`
before the UCM does. This package excludes this one card and leaves every
other card and the saved file alone:

- `/etc/udev/rules.d/90-alsa-restore.rules` is alsa-utils 1.2.16's rule
  file with one leading rule that skips it for the card's platform device.
  `test/alsactl` pins the vendor file: after an alsa-utils update, take the
  new file and keep the rule.
- `alsa-restore.service` restores and stores every other card by its id
  (`rango-alsactl`).
- `/etc/alsa/state-daemon.conf` (alsactl's daemon for all cards) stops the
  audio start.

A manual `alsactl` still reaches the card; the caps in the codec driver
hold for any writer.

## Build and verification

Run `test/all` in this directory (alsa-utils and alsa-ucm-conf enable the
UCM parser test). The modules come from d120 0.1.6-7.3, built from the
Linux revision pinned in its `build-zero`.
