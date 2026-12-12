# Rango silent MPU diagnostic

Pair 0.1.2-5 with d120 0.1.4-5. Install both together and reboot.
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

Codec 42eba8d3b leaves interrupts masked and registers no audio
component. Observe both sides at rom, tuned, locked, started, cal and
ref. The interval from started to cal also includes prevention of
hibernation and a 100 ms delay. Never use these packages for playback.
Return to 0.1.1-1 and d120 0.1.3-2 as a pair with a normal reboot.
