<!-- SPDX-License-Identifier: MIT -->
# omamobile-rango-autologin

The SDDM session `Omarchy (Rango PowerVR)` (`omarchy-rango-auto.desktop`) for
the Pixel 10 Pro Fold. It prefers the PowerVR profile, and starts the stock
software session when the PowerVR profile cannot run. The package also
provides one command that selects which session SDDM logs in to
automatically.

## Start sequence

`/usr/lib/omamobile/rango-autologin/omarchy-rango-auto` logs to the journal
tag `rango-normal-start`. Its decisions, the `RANGO_AUTO_` lines, also go to
`$XDG_RUNTIME_DIR/rango-normal-start.log`: the journal drops its oldest file
first and can lose them while the boot still runs.

1. **Devices.** It checks, up to 150 times 0.2 seconds apart (about 30
   seconds; the bound counts checks, not elapsed time), until exactly one
   DRM card driven by `dc9x00` has both panel connectors and a `powervr` render
   node exists. The display controller can bind late (deferred probe), and
   its card index follows probe order. It logs
   `RANGO_DRM_READY waited_ms=N`, or
   `RANGO_DRM_WAIT_END waited_ms=N kms=K render=R` when the wait
   ends without them (timeout, or more than one candidate card), and goes
   on to the preflight either way. These lines deliberately do not start
   with `RANGO_AUTO_`: that prefix marks the launcher's one decision.
2. **Preflight.** It runs `/usr/lib/omamobile/rango-powervr-session/preflight`
   (package `omamobile-rango-powervr-session`). When the preflight refuses
   (another kernel, no GPU preparation in this boot, the profile is
   missing), it logs `RANGO_AUTO_SOFTWARE_PREFLIGHT_FALLBACK` and starts
   the stock session: `uwsm start -g -1 -e -D Hyprland hyprland.desktop`.
3. **Running session.** If a graphical session is already running or
   stopping, it exits without starting another one.
4. **PowerVR start.** Otherwise it logs `RANGO_AUTO_POWERVR` and starts the
   profile with `OMAMOBILE_RANGO_NATIVE_120=0` (60 Hz).
5. **Display check.** `startup-display-witness.py` samples the panels' TE
   counters for up to 20 seconds, then logs its verdict. It finds the
   panel's card through the device bound to `dc9x00`, not by a fixed card
   index:
   - `advancing`: the panel is counting frames;
   - `stalled`: the panel stopped for 8 seconds. The witness stops the
     launcher, which logs `RANGO_AUTO_SOFTWARE_DISPLAY_FALLBACK` and starts
     the software session once the old session has gone.
6. **Early exit.** A compositor that exits with an error within 25 seconds
   leads to `RANGO_AUTO_SOFTWARE_EARLY_EXIT_FALLBACK` and the software
   session.

Later failures in a running desktop do not restart anything.

## Choosing the automatic-login session

    rango-session-default status
    sudo rango-session-default powervr    # prefer PowerVR, software if its start fails
    sudo rango-session-default software   # always the software session

The command writes `/etc/sddm.conf.d/zz-rango-session.conf` and changes no
other file. SDDM reads that file after `autologin.conf`, which keeps the
user and `Relogin=true`. The choice applies at the next login: log out once,
or restart SDDM. The command fails if a file that SDDM reads later sets
another session, and it names the effective session.

## Tests

    python3 -B test-autologin.py
