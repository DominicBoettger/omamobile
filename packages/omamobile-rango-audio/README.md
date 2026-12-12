# Rango silent PM diagnostic

Pair 0.1.2-11 with d120 0.1.4-11. Install both together and reboot.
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

Codec 83d2e7c03 keeps the protection core stopped after ROM shutdown.
The service retains the v9 input checks. Calibration is never applied.
The loader validates both pinned WMFWs, the respective models and delta
files, writes MEM_RDY and compares 20360 packed PM bytes per codec.
Interrupts stay masked. There is no codec component, MPU lock sequence,
DSP start or playback. The inert card module is present but AoC is offline.

OBSERVED and pm=compared describe completion only. Inspect pm-compare on
both sides. A difference, read failure, missing observation or unexpected
event requires investigation. Always stop at HELD, including on a match.
Return to 0.1.1-1 and d120 0.1.3-2 together with a normal reboot.
