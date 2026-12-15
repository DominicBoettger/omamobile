# Rango protected daily speakers (D1)

Pair 0.1.5-7 with d120 0.1.6-7 only. Gain 6 and PCM 817 stay the ceiling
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
consumes data from this stream. It requires three or more advances less
than 20 ms apart, spanning at least 15 ms and consuming at least 15 ms
of audio after the first advance. The driver binds the EP1 epoch and
rechecks progress before PLAY. Without steady progress by the one-second
deadline the driver refuses the start before PLAY.

EP1 progress alone cannot establish TDM clock lock. With both outputs
off the driver checks levels, routes and both DSP histories. On a cold
start each DSP must report READY with last command zero before PLAY and
WAITING with last command PLAY afterwards. A warm DSP starts from READY
with last command PAUSE and can report RUNNING immediately after PLAY.
Neither response permits AMP enable.

After a first pre-power sample the driver arms the reset cutoff. Power-up,
GLOBAL, the confirmation of both PLL locks, RUNNING, DSP EN and CLOCK_OK,
the two AMP writes and the first renewal must fit within 30 ms. The FIFO
worker runs below the reset worker. The timing report is printed after
shutdown. Its 30 ms window excludes the earlier clock and PLAY phases.
The previous -6 build took 75–85 ms from trigger to stream on in 15 silent
runs. Client frames consumed during startup can be lost.

A controlled stop before arming can interrupt a warm pair between PLAYs.
On cold starts one gate covers both commands with the outputs off. A stop
can wait for that gate. An error still stops the sequence immediately.
After any interrupted PLAY the driver requires verified shutdown, timely
PAUSE on each side that played, both media deltas applied, both DSPs back
at READY with last command PAUSE, and fresh checks of faults and stream
identity before restoring the warm history. A mismatch blocks playback.
Do not retry a faulted pair. Reboot to preload both sides again.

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
UCM parser test). The modules come from d120 0.1.6-7, built from the
Linux revision pinned in its `build-zero`.
