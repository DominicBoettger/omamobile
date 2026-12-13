# Rango v20 silent SPI timing diagnostic

Pair 0.1.2-21 with 0.1.4-21 only. Require a reviewed pin and separate
authorization for the held preload and for one immutable zero stream.
Never continue to normal playback. The codec has no PUP or GLOBAL-on
sequence. AMP stays off. The reset cutoff remains idle.

Both sides must reach WAITING after PLAY and the media delta. Under the
pair lock take two sets of eight paired samples at a requested 4 MHz.
Set 0 includes the full route check. Set 1 omits its twelve reads only
for timing while both outputs stay off. Each set ends with a separate
15-read off profile per side while still WAITING. The real PAUSE and
paired off checks follow. Require both sides and all 36 timing records.

Times use CLOCK_BOOTTIME in ns. Read counts describe the code path,
excluding contention, with no measured CS count or frequency. The
250 ms rejection budget cannot bound a blocked bus. Real power
transitions, IRQ contention, writes, scheduler delays and sleeps need
separate accounting. Do not derive a timeout automatically. Always HOLD.

Release 21 establishes the quiescent BLOCK image before peak setup.
The held preload and the timing run both retain the output checks.
