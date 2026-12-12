# Rango silent MPU diagnostic

Pair 0.1.2-10 with d120 0.1.4-10. Install both together and reboot.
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
verdict requires HOLD. There is no continuation path.

Codec 9cd315bf8 leaves interrupts masked and registers no audio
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

Release 10 configures a 6.144 MHz BCLK reference and records STS2 once
per codec before AoC starts. The diagnostic card exposes only privileged
playback through a dummy link. One eight-second EP1 stream uses 48 kHz,
16-bit stereo, 480/3840 frames and an immutable zero buffer. The card
has no mixer controls or capture PCM. Both codecs remain outside ASoC.

After FORCE, require REF 0x10510, STS2 & 0x107 == 7, GLOBAL 0 and BLOCK
0x20 on both sides. A missing initial lock gives RANGO_PRELOAD=NO_START
only with both no_start records and a clean stream exit. No firmware
starts in that case. The driver checks again during loading, at MPU lock,
at each CORE enable write and after start. Later failures give STOP.
RANGO_PRELOAD=OBSERVED only means the measurement completed. Review
both VIO histories and clock samples separately. Sequential reads cannot
establish continuous lock. AoC, the reference and timing change together.

After a completed trial the AoC stays online, the PCM is closed, and
attempted and held markers remain. Never continue or unload live.
