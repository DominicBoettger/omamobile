# Rango modem provisioning preflight

This workflow stages only the two local configuration files needed by the
Rango modem package. It does not contact a device, start `cbd`/`rfsd`, alter
NV, or install anything. Device reads and any later installation remain with
laptop session t3.

## Preconditions for local staging

On t3, first confirm the two target files are absent on the current native
Rango system. If either exists, stop and inspect it rather than overwrite it.
Then make a fresh read-only NV backup with `tools/nv-backup -d rango --check`
and privately capture `/proc/bootconfig`. Keep both captures private; the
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

After t3 separately confirms the current slot, systemd root, NV verification,
and the two files are still absent, t3 may install only these two staged files
to the canonical paths in a dedicated provision-only window. Read both back
and compare their hashes against the locally verified staging directory, then
re-run the non-start modem preflight. Stop before `cbd`, `rfsd`, profile start,
or any boot/ONLINE operation. If any gate fails, leave CPIF OFFLINE and stop.
