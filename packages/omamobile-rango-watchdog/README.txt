omamobile-rango-watchdog 0.1.0-1 (DRAFT for review, oma-gpu-zls)

Why. A hang on Rango today never resets the phone unless every CPU stalls:
systemd's reboot watchdog sits on /dev/watchdog0 (cl0, 200c4000, expiry
action 0: an interrupt stage, no reset) and cannot ping it anyway
("Failed to ping hardware watchdog /dev/watchdog0: Operation not
supported"), and soft lockups are only logged (records/gpu-msaa-8-k1/
HANG-ANALYSIS.md). wdt-reset-1 measured that cl1 (/dev/watchdog1,
200c5000, expiry action 1) resets the SoC, keeps slot B's retry counter
and keeps pstore's console across the reset.

What it installs.
- /usr/lib/systemd/system.conf.d/50-rango-watchdog.conf:
  WatchdogDevice=/dev/watchdog1, RebootWatchdogSec=2min. A shutdown that
  hangs resets after 2 minutes instead of never.
- /usr/lib/sysctl.d/50-rango-softlockup.conf: kernel.softlockup_panic=1.
  A soft lockup (a CPU stuck in the kernel for 20 s) panics; panic=10 on
  the command line reboots; pstore keeps the panic.
- rango-watchdog-arm.service (static, pulled in by multi-user.target):
  sets systemd's RuntimeWatchdogUSec to 30 s over D-Bus, only if
  /dev/watchdog1 is 200c5000 and its sysfs options carry
  WDIOF_KEEPALIVEPING (0x8000). It reads sysfs only and never opens a
  watchdog. One line WATCHDOG_ARM=armed|skipped <why>|failed <why>.

Kernel requirement. The runtime watchdog needs the boot kernel with linux
rango-wip/d120-wdt-keepalive-1 81f37bd4e (google_wdt advertises
WDIOF_KEEPALIVEPING; options 0x8180 instead of 0x180). On the running
kernel (d120-dsi-host-reset 658e5a3aa) the service prints
"skipped no keepalive (options 0x180)" and only the reboot watchdog and
softlockup_panic apply. Never set RuntimeWatchdogSec statically: an opened
watchdog that cannot be pinged expires, the phone would reset in a loop,
and a watchdog reset does not use up slot B's retries.

Way back. Remove the package and reboot: no file outside the package is
changed; the runtime value set over D-Bus lasts only until the reboot.

Test. test-watchdog-arm.sh runs the arm script against fake sysfs trees
and a fake busctl (no root, no device).
