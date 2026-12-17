# Rango stereo media profile

Use one aarch64 package on all phones. The Rango device package from
omamobile #1461 must include the early module block and the session links
in this series. The system generator leaves other boards' vendor units
alone. It selects the Rango backend only on `google,lga-rango` with
an enabled AoC, the speaker pair property and enabled SPI18.

## Integration contract

Apply the matching Laguna kernel series. The common `aoc.dtso` enables
GSA, mailbox 0 and its syscon for authentication, including capture.
Opt into the protected pair with `DTB_OVERLAYS="gpu aoc audio"` only on
an image with this board policy and the local inputs below. The stock
descriptor remains on `gpu aoc`. The two speaker phandles and SPI18
enablement must travel together. The release kernel needs
`CONFIG_SND_SOC_CS35L43=m` and `CONFIG_SND_SOC_GOOGLE_LGA_AOC=m` in
its shared fragment. The device fragment is for bring-up only.

Keep both modules out of the initramfs. The board package blocks aliases,
dependency loads and ordinary explicit modprobe requests, and excludes
this card from ALSA restore. On the AoC-only tree the board unit loads
the card with `--ignore-install` only if the pair property is absent and
SPI18 is disabled or absent. On the speaker tree the selected protection
service owns the exception. It publishes the PipeWire and WirePlumber
configuration in /run before probing. The graph runs as the session owner.
The service replaces the GS201-specific unit for this boot and reuses the
watch unit with a backend drop-in. Keep kernel firmware autoload off and
disable any other AoC loader. Never retry a failed probe on the same boot.

1. Match `google,lga-rango`, the device tree and the kernel. Keep the
   modular codec out of early alias loading and ALSA state restore.
   Arrange exactly one owner for AoC firmware startup. Never reload
   firmware into a running AoC.
2. Stage the six verified vendor files and the phone's own calibration
   before probing either amplifier. Require both codecs to bind and
   remove the temporary calibration after both probes, including on
   failure. A partial pair, missing file or mismatch stops startup.
   Never fall back to default calibration or another tuning.
3. At idle require both volatile ALSA controls `L Speaker Protection`
   and `R Speaker Protection` to read true. Their presence identifies the
   UCM interface but does not establish health. The kernel owns the
   running guard, interrupt fault latch and independent cutoff. Do not
   poll the idle controls during playback.
4. Activate the staged UCM files, rate policy and WirePlumber graph as
   one set before user sessions. Require the stereo route through the
   loaded plugin during a silent first stream. Failure must leave no
   public raw speaker fallback. Keep capture on the PDM path.
5. On rollback restore the matching kernel, overlays and package together.
   A failed start must stay muted until a fresh boot.

## Local inputs only

Use the owner's Rango factory image CP4A.261105.040.A1. Extract the vendor
filesystem read-only. Copy the following files from its `firmware/`
directory, preserving case, to `/usr/lib/firmware/updates/cirrus/rango/` locally.

- `cs35l43-dsp1-spk-prot.wmfw` and `R-cs35l43-dsp1-spk-prot.wmfw`
- `cs35l43-dsp1-spk-prot.bin` and `R-cs35l43-dsp1-spk-prot.bin`
- `cs35l43-delta-3-spk-prot.bin` and `cs35l43-delta-4-spk-prot.bin`

Check every SHA256 against the board table in
`sound/soc/codecs/cs35l43-board.c`. The two model files and the media
deltas are side-specific. The driver validates sizes and hashes again.

Also provide the extracted AoC image at `/usr/lib/firmware/google/aoc-rango.bin`
matching the digest in `policy`. The assets and calibration stay local.

For calibration use only this handset's unmounted persist partition.
Identify it by partition name and verify its device number. Read its
F2FS filesystem with `ro,norecovery,nodev,nosuid,noexec` in a private
mount namespace. Copy the complete 48-byte `audio/speaker.cal` to a
fresh root-only noswap tmpfs in the initial mount namespace at `/run/rango-dsp-input` (0700), file
`speaker.cal` (0400). Compare privately, unmount and verify the source
was unchanged. The codec validates both records and reads back each
side's applied calibration twice. Never put firmware, calibration, their
contents or a persist image in the repository or package.

## Level and limits

`limits` selects the provisional media values used by builds 29 and 30.
The kernel independently caps gain at code 1, PCM at 817 and boost
inductor peak at 1800 mA. The latter is not a voice coil current limit.
At 48 kHz the folded media profile applies a 3082 Hz bell (Q 0.63,
−7.3 dB) to the top speaker on L after input sanitation. R has no bell.
A worker reads logind LidClosed. Open or unavailable selects unity.
A 2400-frame crossfade preserves filter history across transitions.
The detector and audio both see the equalised input. A fourth-order
900 Hz high-pass and FIR precede the shared stereo gain, so limiting
on either side can affect both outputs.

The planner overlaps two 24 ms gain ramps and reports 2304 frames
(48 ms) through the LV2 latency port. The public loopback propagates
this delay to clients. Scheduling and hardware buffering add further
latency. Peak (6129 S16), sliding energy and resonator limits retain
the previous scale. The terminal check covers a completed fade only.
A graph interruption can discard it. In offline tests a hard cut on
one folded music clip reached 4.606 times the D29 running reference
(rounded). The earlier filter reached 6.84 on a different dense clip.
Neither example bounds arbitrary streams or measures physical travel.
The model gives no absolute excursion or continuous thermal limit.

The private graph constrains ordinary session routing. A process with
direct ALSA access can bypass the filter at the same hardware ceiling.
Dedicated PCM and mixer ownership, including pre-opened descriptors,
capture and session loss, needs a separate access-control change.

Run `test/all` from the package directory. The optional
`profiles/rango/test/speaker/run` needs NumPy, PipeWire, WirePlumber and
a private D-Bus session. It tests the model, missing policy and manager
exit on a synthetic sink. No device recording is needed. Hardware
acceptance still requires cold and warm stereo, microphone reopen,
volume restore, suspend and resume, reboot, protection and cutoff
verification, plus the existing GPU checks on the combined build.
