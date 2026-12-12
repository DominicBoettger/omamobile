# Rango protected media candidate

Pair 0.1.2-3 with d120 0.1.4-3. Install both together and reboot.
On the host, extract the six speaker files from the stock CP4A vendor image with
`tools/extract-vendor-firmware -d rango -p -o NEW_STAGE vendor.img`. From
`NEW_STAGE/usr/lib/firmware/updates/cirrus/rango` verify the files against
`NEW_STAGE/rango-speakers.sha256` using an absolute manifest path.
Only those six files go into the corresponding firmware directory. No package
owns them. Neither the files nor the device calibration can be redistributed.

On each boot the service mounts persist read-only with norecovery in a private
mount namespace. It transfers the local calibration to noswap tmpfs for probe
and removes it before starting the AoC. Any failed validation blocks startup.
The temporary media-only profile excludes the receiver pending separate tuning.
No automatic fallback to an unprotected route. Gain 1 at Speaker enable,
ceiling 6, PCM 817. The daemon-wide 48 kHz and quantum limit 1024 remain in
effect for the 480 × 8 playback buffer with 960 frames of headroom.

Revert as a pair to 0.1.1-1 and d120 0.1.3-2 with a normal reboot.

At boot both codecs must report media=validated with the amplifiers off.
This checks the pinned input hashes, profile layout and static DSP
state. The codec applies the media delta on first PLAY before GLOBAL.
During playback both sides must report media=applied and audio=2.
There is no established idle heartbeat cadence.
