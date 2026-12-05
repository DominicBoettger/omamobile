# Rango modem provisioning preflight

This workflow stages only the two local configuration files needed by the
Rango modem package. It does not contact a device, start `cbd`/`rfsd`, alter
NV, or install anything. Device reads and any later installation remain with
laptop session t3.

## Preconditions for local staging

On t3, first record which of the two target files exists on the current native
Rango system. If exactly one exists, read it back into a private capture and
validate it against the locally staged expected counterpart before installing
anything. Never overwrite an existing target. A mismatch or malformed file
means stop and report it. Then make a fresh read-only NV backup with
`tools/nv-backup -d rango --check` and privately capture `/proc/bootconfig`.
Keep both captures private; the
bootconfig contains the device CDT identifier and the backup contains private
NV data. Do not copy either into this repository or send it to whitewiddow.

The backup must identify `device: rango`; all six modem inputs must have
matching `SHA256SUMS` entries and partition records showing `ro=1 mounted=0`.
The staging tool verifies their image hashes. The bootconfig must identify
slot `_b` and contain one valid ten-field CDT identifier whose platform,
product, and stage fields are nonzero. These checks are consistency gates;
they do not authorize a modem start.

## Stage and verify

Run locally on t3 (paths below are private, mode-600 capture paths chosen by
t3; the output directory must be new and outside the NV backup):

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

Files are mode 0600, directories mode 0700. The tool refuses overwrite,
malformed or ambiguous bootconfig, a non-Rango or writable/mounted backup,
hash mismatch, and staged-file tampering. It prints no CDT or NV hashes.

## Later device-side gate

After t3 confirms the current slot, systemd root and fresh NV verification,
stage and verify the expected pair locally. For every target that already
exists, require a regular non-symlink file with mode 0600, read it back
privately, and compare it silently with the expected staged counterpart
(`cmp -s`). If it differs, stop without overwriting it. Install only absent
targets, then read back and compare both canonical files. This is a
provision-only step: no
CPIF setup or daemon start in that window. If either target fails validation,
leave the device files unchanged and stop.

For the later modem sequence, verify the provisioned files, vendor closure,
package versions, slot and NV first. Then bind CPIF through OFFLINE using the
approved module set with `pcie-gs201-cp allow_hw=1` while PCIe remains
disabled. Confirm `allow_hw=Y`, CPIF OFFLINE, and absent `cbd`/`rfsd`. Only
after that run the full daemonless `modem preflight`, because
`profile_check` requires `/dev/umts_boot0`, `/dev/umts_rfs0`, and
`/sys/devices/platform/cpif`. Stop on any refusal and keep `cbd`/`rfsd` absent.
The CP start is a later, separate step.
