# TEST ONLY. No AMP enable. Interrupt PLAY and measure the next start. Never install for daily use.

The following describes the underlying production driver.

# Rango protected daily speakers (D1)

Pair 0.1.5-7.1 with d120 0.1.6-7.1 only. Gain 6 and PCM 817 stay the ceiling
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

Each stream with both speakers requested starts the pair once the AoC is
seen to read it steadily after its clock edge: at least three advances less
than 20 ms apart, spanning at least 15 ms and consuming at least 15 ms
of audio after the first advance. The steady reading can take about
35 ms. The beginning of a stream can still be lost before AMP enable. If that does not
come within a second, the stream stays silent and nothing is sent to the
amplifiers. Before the start both sides' levels and routes with the AMP
outputs off and the reading, right before the first DSP command, are
checked, and a first sample of both sides is taken.
Then the reset cutoff is armed; PUP, GLOBAL, RUNNING with PLL lock, DSP EN
and CLOCK_OK, then AMP left and right follow within an absolute 30 ms
deadline. The start runs in a FIFO thread of its own, behind the cutoff's
worker and ahead of every normal task. Once the stream is off the codec
logs the start's samples and the points in time of the start and the stop,
each with its thread, CPU, scheduling class and the time the thread had
waited for a CPU.

An interruption before arming can leave the pair with different mailbox
histories. Only a verified common READY state after PAUSE, with both
media deltas applied, can qualify for warm restart. The driver checks
both histories before sending the left PLAY and checks each again before
its own PLAY. After a cold interruption following only the left PLAY the
next start stays blocked. Reboot to preload both sides again.

While the AMPs are on, a guard samples both sides every 20 ms (enables,
state, clock, sticky faults, levels, routes, EP1 progress) and renews an
independent reset cutoff to 100 ms. Any failed or missing sample trips the
cutoff: both codecs are held in reset until the next boot.

A stop (trigger, close, XRUN, route change, suspend) has 30 ms from its
request. The thread that asks for it ends the renewals at once and waits
for the start's FIFO thread, which turns both AMPs off, pauses under GLOBAL
and powers down with PDN_DONE before the guard disarms. A fault and a
removal trip the cutoff and stop in place. System sleep is refused while a
stream or its cleanup is pending.

Known limit: a stream that is stopped after the first DSP command and before
the AMPs are on, some 40 ms of every start, leaves the pair refused until
the next boot.

A second stream in the same boot meets a DSP that has run before: its PLAY
is accepted only after a stop verified down to READY with LAST_CMD PAUSE.

There is no earpiece yet: its first start on the phone failed the digital
check and left the speakers off until the next boot. The codec refuses
`L Earpiece Switch` on and ASPRX1 as a `PCM Source` before any state or
register access, the UCM has no such device, and a left-only request keeps
both AMPs off.

The tick, span and EP1 limits are model values until the silent
measurement; they are not a hardware latency guarantee. The cutoff does
not prove protection.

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
UCM parser test). The modules come from d120 0.1.6-7.1, built from the
Linux revision pinned in its `build-zero`.
