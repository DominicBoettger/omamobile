# Rango silent MPU diagnostic

Pair 0.1.2-9 with d120 0.1.4-9. Install both together and reboot.
On the host, extract the six speaker files from the stock CP4A vendor image with
`tools/extract-vendor-firmware -d rango -p -o NEW_STAGE vendor.img`. From
`NEW_STAGE/usr/lib/firmware/updates/cirrus/rango` verify the files against
`NEW_STAGE/rango-speakers.sha256` using an absolute manifest path.
Only those six files go into the corresponding firmware directory. No package
owns them. Neither the files nor the device calibration can be redistributed.

On each boot the service mounts persist read-only with norecovery in a private
mount namespace. It transfers the local calibration to noswap tmpfs for probe
and removes it before reporting AUDIO_BOOT=HELD. Any detected failure
reports AUDIO_BOOT=STOP. A killed or missing service without a final
verdict requires HOLD. There is no AoC start or continuation path.

Codec 5a921734b leaves interrupts masked and registers no audio
component. Observe both sides at rom, tuned, locked, started, cal and
ref. The interval from started to cal also includes prevention of
hibernation and a 100 ms delay. Never use these packages for playback.
Return to 0.1.1-1 and d120 0.1.3-2 as a pair with a normal reboot.

Each side also logs the raw XM/YM/PM address and status pairs at
rom, tuned, locked, started and ref. Each bulk read follows its phase
sample. Compare the
two status observations before attributing an address to a fault.
The 28 mpu-xm records use loaded IDs, versions and bases with lengths
from the pinned WMFW in 24-bit words. VIO_ADDR units remain unknown.

The BIN loads after algorithm discovery and before control cache
initialization. The codec checks all 323 writes against the pinned
model in order and verifies their contents before starting the core.
The three additional reads also change timing relative to release 6.

Release 8 observes two unnamed XM words at tuned, started and ref.
After the started and ref VIO pairs, the codec polls the 24-byte
EVLOG_HEADER up to five times, sleeping 1–2 ms after each zero first
word. It records that word per attempt, the boot context, four counters,
core control, HALO state, ERROR and scratch. A zero header after five
reads is recorded without following a pointer or acknowledging a fault.
These sequential samples affect timing. No BOOT_PC control is known.
Keep the device held regardless of the values.

Release 9 adds a halo-clock record immediately after the locked and
started VIO pairs, before the started EVLOG poll. Seven sequential
uncached reads report REFCLK_INPUT, IRQ1_STS_2, DSP1_CLOCK_FREQ,
PWRMGT_CTL (MEM_RDY bit 1), GLOBAL_SAMPLE_RATE, CCM_CORE_CONTROL and
HALO_STATE. Compare the raw values on each side. The FORCE request
(bit 16 of REFCLK_INPUT) alone cannot establish clock lock. The added
reads take time. A read failure stops the diagnostic. No values enable
audio or cause a clock change.
