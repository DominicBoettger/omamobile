<!-- SPDX-License-Identifier: MIT -->
# omamobile-rango-autologin

The SDDM session `Omarchy (Rango PowerVR)` (`omarchy-rango-auto.desktop`) for
the Pixel 10 Pro Fold. It prefers the PowerVR profile, and starts the stock
software session when the PowerVR profile cannot run. The package also
provides one command that selects which session SDDM logs in to
automatically.

## Start sequence

`/usr/lib/omamobile/rango-autologin/omarchy-rango-auto` logs to the journal
tag `rango-normal-start`.

1. **Preflight.** It runs `/usr/lib/omamobile/rango-powervr-session/preflight`
   (package `omamobile-rango-powervr-session`). When the preflight refuses
   (another kernel, no GPU preparation in this boot, the profile is
   missing), it logs `RANGO_AUTO_SOFTWARE_PREFLIGHT_FALLBACK` and starts
   the stock session: `uwsm start -g -1 -e -D Hyprland hyprland.desktop`.
2. **Running session.** If a graphical session is already running or
   stopping, it exits without starting another one.
3. **PowerVR start.** Otherwise it logs `RANGO_AUTO_POWERVR` and starts the
   profile with `OMAMOBILE_RANGO_NATIVE_120=1`: the panels' 120 Hz modes
   (`rango-monitors.lua` in `omamobile-device-rango` grants them only to
   the PowerVR profile; the software session stays at 60 Hz).
4. **Display check.** `startup-display-witness.py` samples the panels' TE
   counters for up to 20 seconds, then logs its verdict:
   - `advancing`: the panel is counting frames;
   - `stalled`: the panel stopped for 8 seconds. The witness stops the
     launcher, which logs `RANGO_AUTO_SOFTWARE_DISPLAY_FALLBACK` and starts
     the software session once the old session has gone.
5. **Early exit.** A compositor that exits with an error within 25 seconds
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
