# Rango silent MPU diagnostic

Pair 0.1.2-6 with d120 0.1.4-6. Install both together and reboot.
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

Codec 5f544adaf leaves interrupts masked and registers no audio
component. Observe both sides at rom, tuned, locked, started, cal and
ref. The interval from started to cal also includes prevention of
hibernation and a 100 ms delay. Never use these packages for playback.
Return to 0.1.1-1 and d120 0.1.3-2 as a pair with a normal reboot.

Each side also logs the raw XM/YM/PM address and status pairs at
started and ref. Each bulk read follows its phase sample. Compare the
two status observations before attributing an address to a fault.
The 28 mpu-xm records use loaded IDs, versions and bases with lengths
from the pinned WMFW in 24-bit words. VIO_ADDR units remain unknown.
