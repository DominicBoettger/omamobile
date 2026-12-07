Rango guarded d120 GPU preparation (offline candidate)
======================================================

This is a manual companion to the already signed Omarchy PowerVR
session, for the observed e28 kernel, Guard 42cf and native helper -8.
It models the host staging sequence that has already booted that stack.
Installing this package alone adds a tool and two pinned modules under
a private userspace directory, outside the ordinary kernel module
tree. No systemd unit, module autoload file, initramfs hook, SDDM
entry or global desktop environment is installed. The existing
Omarchy entry, lock, watchdog and Guard remain separate.

Once authorized on the exact normal guarded Slot B boot, the operator
can run the read-only check, then explicitly prepare:

  sudo rango-gpu-prep check --firmware /local/operator/rgx.fw.signed
  sudo rango-gpu-prep prepare --firmware /local/operator/rgx.fw.signed

The path above is an operator-supplied local file. The package contains
no firmware. It accepts only the pinned CP4A bytes. The tool verifies
the e28 running notes, board, Slot B, current root-boot-pending boot ID,
exact installed -8 helper, normal ext4 root, tmpfs /run, inactive
Fastboot maintenance and idle CPIF. The Guard wrapper's device image
identity comes from the guarded boot procedure; the tool does not
read boot partitions, invoke the Fastboot helper or create a Guard
marker. The qualified script requires the same idle CPIF state as
host staging and never stops or starts a modem unit.

Preparation requires no bound GPU or PFSM and no legacy secure-stage
attempt. An already-loaded, exactly pinned, unbound stock PowerVR
module with zero references may be removed, matching observed host
staging. Other loaded bits, prior attempts, occupied firmware search
scope and standard-path firmware cause refusal. At explicit prepare,
a boot-local modprobe block suppresses the two GPU aliases/explicit
loads, while the tool loads the dependencies and then explicitly
loads the pinned PFSM and demand PowerVR modules. The three DRM
dependencies are checked by loaded build notes. The tool rejects
GPU asynchronous probing and passes async_probe=0 on both insmods.
The stock Rango
package is unchanged, so its original boot behavior is unchanged.
The prep modules have no boot-time autoload path. The private modules
are not copied into /usr/lib/modules, and depmod is not run.

Only /run holds the private firmware copy and attempt/ready receipts.
The temporary firmware search scope is restored after module admission,
including on ordinary command failure or a handled interruption.
An existing foreign firmware search scope is never replaced. After
the recorded first attempt, a failure is terminal for that boot.
The tool neither retries nor removes a possibly started provider or
PowerVR instance. The boot-local GPU modprobe block stays until reboot.
A forced process kill can leave the temporary scope and receipt;
use the existing guarded recovery for that boot.

Success requires exact loaded notes and expected PowerVR parameters,
both driver bindings and a render node belonging to that GPU.
Repeating a successful prepare verifies those properties, makes no
module or firmware writes and does not need the local firmware again.
The first prepare accepts the already qualified module options
exp_hw_support=1, laguna_color_render=1, laguna_test_d24s8=1,
laguna_demand_khz=1094000 and laguna_demand_hold_ms=36.
Optional VM diagnostics remain off. The tool does not write min_freq.
After success select the existing signed PowerVR session at the greeter.
Use the original Omarchy entry for the software desktop.

This unsigned package is staged for offline review and test only.
Neither package installation nor device preparation was performed here.
First acceptance needs a fresh guarded boot with an empty firmware
search override and no legacy attempt. After prepare, verify that
the search path is empty and the private copy removed. Then verify
runtime idle/resume followed by rendering with that same empty path.
The pinned driver retains its firmware reference and authenticated
state across runtime suspend/resume. This source behavior has not
yet been qualified using this tool.
Source for the two exact modules is the audited demand-module-sources
archive in work/rango-d120-repro-audit, SHA256
fc0af8c194044520682028b721de18cf3288cf239cc3b5566661cb69d576628e.
The audited project manifest is work/rango-d120-rebuild-pins.json.
