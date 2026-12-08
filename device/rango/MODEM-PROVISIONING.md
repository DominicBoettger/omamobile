<!-- SPDX-License-Identifier: MIT -->
# Rango modem provisioning

The Rango modem profile needs two device-specific files that this repository
cannot ship: the modem properties carrying the phone's CDT identifier, and the
checksums of the phone's own modem NV images. `tools/rango-modem-provision`
stages both from private captures on the host. It never contacts a phone,
starts `cbd` or `rfsd`, writes NV or installs anything.

## Inputs

* A fresh read-only NV backup made with `tools/nv-backup -d rango --check`.
* A private capture of the phone's current `/proc/bootconfig`.

Keep both private. The bootconfig contains the phone's CDT identifier and the
backup contains its NV data. Never commit them or attach them to an issue.

The backup must identify `device: rango`. All six modem inputs need matching
`SHA256SUMS` entries and partition records showing `ro=1 mounted=0`, and the
tool verifies their image hashes. The bootconfig must name the system slot
`_b` (Omamobile installs to slot B on Rango, see `device.conf`). It must also
contain exactly one valid ten-field CDT identifier whose platform, product and
stage fields are nonzero. These checks are consistency gates; passing them
does not authorize a modem start.

## Stage and verify

Use private paths for the captures. The output directory must be new and
outside the NV backup.

```sh
umask 077
tools/rango-modem-provision stage \
  --bootconfig /private/path/bootconfig.capture \
  --nv-backup /private/path/rango-nv-backup \
  --out /private/path/rango-modem-provision
tools/rango-modem-provision verify /private/path/rango-modem-provision \
  --bootconfig /private/path/bootconfig.capture \
  --nv-backup /private/path/rango-nv-backup
```

The output contains only:

* `var/lib/omamobile-vendor/modem/props.conf`, with the same CDT value in
  `ro.boot.cdt_hwid` and `persist.vendor.modem.cdt_hwid`;
* `etc/omamobile/modem-nv.sha256`, the six checksums from the fresh backup;
* `SHA256SUMS`, covering those two staged files.

Files are mode 0600 and directories mode 0700. The tool refuses to overwrite,
and it refuses a malformed or ambiguous bootconfig, a non-Rango or
writable/mounted backup, a hash mismatch and tampered staged files. It prints
no CDT value or NV hash.

## Installing on the phone

Before installing, confirm the current slot, the systemd root and a fresh NV
verification. Every target that already exists must be a regular file (not a
symlink) with mode 0600. Read it back privately and compare it silently with
its staged counterpart (`cmp -s`). If they differ, stop without overwriting
anything. Install only absent targets, then read back and compare both files.
Provisioning is a separate step: it sets up no CPIF and starts no daemon.

## Before the first modem start

1. Verify the provisioned files, the vendor closure, the package versions, the
   slot and the NV checksums.
2. Bind CPIF up to OFFLINE with `pcie-gs201-cp allow_hw=1` while the PCIe root
   complex stays disabled. Confirm `allow_hw=Y`, CPIF OFFLINE, and that no
   `cbd` or `rfsd` runs.
3. Run the daemonless preflight,
   `omamobile-vendor-chroot modem preflight` (omamobile-gnss 0.2.13 or later).
   - It sets up the temporary RAM copies and runs the profile checks, including
     the stock NV checksum check.
   - It exits without starting daemons and leaves the persistent NV overlay
     untouched.
   - It requires `/dev/umts_boot0`, `/dev/umts_rfs0` and
     `/sys/devices/platform/cpif`.

   Stop on any refusal. `modem check` alone checks preconditions only; it
   does not copy or verify partition contents.

## CP start prerequisite: the PCIe root complex

The S5400 modem sits behind the Laguna PCIe0 root complex. The base device
tree leaves the root complex and its providers disabled:

* `/soc/pinctrl@c580000`, the HSION PERST pinctrl provider;
* `/soc/interrupt-controller@c253000` and
  `/soc/interrupt-controller@c253020`, the PCIe0 GIA interrupt providers;
* `/soc/pcie@c500000`, the root complex.

An overlay has to enable all four nodes. Enabling only the root complex
leaves its GPIO and interrupt references without providers.
`pcie-gs201-cp allow_hw=1` permits hardware calls but enables no node. Before
loading such an overlay, check that `/__symbols__/pcie0` resolves to
`/soc/pcie@c500000`, and stop if it does not. The probe runs on demand and
does not request link training. A DWC `Device not found` message is expected,
and the GIA interrupt counters must stay quiet.

The Laguna provider registers its controller in `google_lga_pcie_probe()`
only after a successful probe. Without a registered controller,
`google_pcie_rc_poweron()` fails and CPIF has no S5400 endpoint to bind.

On Rango, the `omamobile-modem` profile checks that the root complex is
enabled and bound to `google-lga-pcie`:
- the systemd starter runs the check before setup;
- the profile repeats it right before it starts `rfsd`.

So `cbd` never starts without the PCIe provider. The shared `modem check`
command runs the check only with `OMAMOBILE_MODEM_REQUIRE_RANGO_PCIE=1`, and
the daemonless preflight skips it, so both can run while PCIe is still
disabled.
