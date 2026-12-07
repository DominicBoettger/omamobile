<!-- SPDX-License-Identifier: MIT -->
# Rango: from Linux to Fastboot

A running omamobile development system on the Pixel 10 Pro Fold can enter the
bootloader's Fastboot mode without buttons. The kernel stores the bootloader
reboot reason in the MAX77779 scratchpad before it restarts.
`omamobile-rango-fastboot-native` quiesces Linux first. An operator drives it
over the USB ACM console.

## Parts

| Layer | Source | Role |
| --- | --- | --- |
| Kernel | linux-omamobile `rango/recovery`, commit `1e229261f` | Writes and reads back the bootloader reason over SPMI (see below). |
| Device tree | same commit, `lga-rango.dts` | Adds the scratchpad node `max77779sp@1` (`maxim,max77779sp-spmi`, SPMI USID 1). |
| Kernel config | `device/rango/kernel.config` | `CONFIG_WATCHDOG_SYSFS=y`, so the helper can read the watchdog state. |
| Initramfs | `initramfs/init` and two descriptor keys | Writes the boot marker and provides the USB gadget (see below). |
| Package | `packages/omamobile-rango-fastboot-native` | The helper `rango-fastboot-native`, the console and maintenance units, and the rfkill drop-ins. |
| Operator tool | `rango-acm-rendezvous.py` in the package directory | Signed requests over the ACM console. It is not installed by the package. |

**Kernel.** `drivers/spmi/spmi-max77779-reboot.c` is built in when
`CONFIG_SPMI_SMARTDV=y`. Only on `google,lga-rango`, `reboot(2)` calls it
before `kernel_restart()`. On a failed transfer, readback or restore it
returns an error instead of restarting. Plain restarts and the PSCI reset
path are unchanged. Below that commit, the branch carries three Rango modem
PCIe commits from the same tested kernel lineage.

The `CONFIG_POWER_RESET_PIXEL_V3` entry in the kernel fragment has no driver
in the Laguna kernel branches. The scratchpad driver above is what reaches
the bootloader on Rango.

**Initramfs.** The development boot image is built with the descriptor keys
`INITRAMFS_ROOT_LABEL=omamobile-root` and
`INITRAMFS_ROOT_MODE=persistent-development`.
- They are local development settings: `initramfs --release` refuses them
  (see `docs/RELEASES.md`).
- After its last storage-guard check, the initramfs writes the boot ID to
  `/var/lib/omamobile/root-boot-pending`, then hands over to systemd.
- While that marker exists, the next boot holds in the initramfs.
- The initramfs also creates the USB gadget. Its ACM port `ttyGS0` and NCM
  interface `usb0` (172.16.42.1) survive the switch to the root.

## Pins

The helper and the operator tool refuse to act unless every pin matches:

- **Kernel.** The helper compares the complete `/sys/kernel/notes` with
  `PAIRED_NOTES`: the raw `.notes` section of the kernel's `vmlinux`,
  kept as hex in `kernel.notes.hex`. The current pair is the d120 Rango kernel with the DSI
  host reset, GNU build ID `e2943859c55e158611722770ca2117f015a03807`. Any
  other kernel build is refused. A new kernel needs a new package release:
  1. Replace `kernel.notes.hex` and `PAIRED_NOTES`.
  2. Rename the old notes to `kernel-<name>-test.notes.hex` and add them to
     the refusals in `test-pin.py`.
  3. Bump `pkgrel`.
  4. Update `NATIVE_HASH` in the operator tool.
- **Identity.** The helper also requires:
  - the `google,lga-rango` compatible and the scratchpad node;
  - slot `_b` in `/proc/bootconfig`;
  - a root-owned boot marker holding the current boot ID.
- **systemd.** `RFKILL_FRAGMENTS` pins the stock `systemd-rfkill.socket` and
  `systemd-rfkill.service`, and `RFKILL_DROPIN_HASH` pins the package's
  drop-in. A systemd update that changes those units needs a new release.
- **Operator tool.** `NATIVE_HASH` pins the installed helper, and
  `UNIT_PINS` pins the three `rango-return-proof` units.

## Flow

1. **Prepare.** Run `rango-fastboot-native prepare` as root over SSH.
   - It checks the identity above.
   - It refuses active modem units, loaded modem drivers, modem device nodes
     and the CP boot latch.
   - Then it starts the password-protected `sulogin` console on `ttyGS0`
     (`rango-fastboot-console.service`).
   - Confirm a working login on the ACM port before going on.
2. **Request.** `rango-fastboot-native request` runs only from that
   console.
   - **Preconditions:** the ext4 root, no swap, no further persistent
     mounts, the expected watchdog inventory with kernel keepalive, and no
     systemd runtime watchdog.
   - **Quiesce:** it isolates `rango-fastboot-maintenance.target` and stops
     user managers, sessions, udev, journald and `systemd-rfkill`. A
     runtime marker and the drop-ins keep `systemd-rfkill` from starting
     again. It then checks for remaining jobs and processes.
   - **Root:** it runs `syncfs`, remounts the root read-only and verifies
     it.
   - **Reboot:** then it calls `RESTART2("bootloader")` directly. If the
     call returns, Linux stays in maintenance.
3. **Resume.** `rango-fastboot-native resume` restores only the original
   root mount mode of this boot.
   - `EUCLEAN` means the RSBM restore was not confirmed. Treat it as a
     finding, not as success.
   - Do not switch back to `default.target`. That would replay the boot
     services.

## Operator tool

`rango-acm-rendezvous.py` carries one signed verb per round over the ACM
console: `check`, `request`, `resume` or `return-linux`. The phone signs its
messages with its Ed25519 SSH host key. The operator signs with a key that
root's `authorized_keys` lists without restrictions.

- **On the phone.** Stage the tool for one boot as
  `/run/rango-fastboot-return/rango-acm-rendezvous.py`. Then run, as root:
  - `activate OPERATOR.pub [--enable-request]`, which replaces the console's
    command with the signed server through a runtime drop-in;
  - `arm check|request`, which prepares a round.
- **On the host.** Run
  `connect VERB --tty /dev/ttyACMn --boot-id BOOT_ID --host-pub PHONE_HOST_KEY.pub --operator-key OPERATOR_KEY`.

`return-linux` would prove a resumed Linux over a single, time-bounded SSH
login on the USB network address. That proof stays closed until a
proof-only shell and PAM profile is reviewed: `verify-proof-profile` refuses
until then.

## Tests

In the package directory, run:

    python3 -B test-native.py
    python3 -B test-pin.py
    python3 -B test-rendezvous.py

They mock the hardware, systemd and SSH edges. On the phone, a signed request
reached ABL Fastboot with release 0.1.1-10.2. That release has the same code,
but pins the kernel build before this one, and its two modem refusal
messages read differently.

## Open

- Package the operator tool's phone side instead of staging it below `/run`.
- Generate `kernel.notes.hex` and `PAIRED_NOTES` from the kernel build.
- Review a proof-only shell and PAM profile for `return-linux`.
- Rebase `rango/recovery` onto the current Laguna kernel base.
