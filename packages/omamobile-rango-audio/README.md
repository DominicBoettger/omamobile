# Rango silent protection preload candidate

Pair 0.1.2-18 with d120 0.1.4-18 for offline review only.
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
verdict requires HOLD. The boot service has no AoC start or continuation path. Only an independently reviewed digital controller could start a bounded zero stream.

Codec c61ac68ce63a uses normal fault handling and registers its ASoC
component. Interrupt sources stay masked until the handler is installed.
The test service holds the AoC offline, checks for an absent sound card
before and after probe, and accepts no continuation argument. Limits
remain at gain 6 and PCM 817. The test must end on HOLD even on success.

Each side independently verifies its program, starts using the cached
ROM control word, checks live CCM and fault status, and compares its own
CAL_R_SEL after writing and again after restoring SPI and REF.
Only success is reported. The calibration values stay private.
A separate CP4A review must check both started and ref samples for the
event buffer and RAM initialization count. Neither verified calibration
nor a quiet preload demonstrates protection under speaker load.
