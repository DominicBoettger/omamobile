# Experimental Rango PowerVR session

Select **Omarchy (PowerVR, experimental)** at SDDM for the opt-in profile.
The original Omarchy entry remains available for the software desktop.
The package adds a new session file and a private userspace payload.
It contains no install script, systemd units, module configuration,
boot artifacts, firmware, or modem files. It does not configure SDDM
autologin; verify the existing autologin Session still names the software
entry if autologin is in use.

Prerequisites are the separately staged guarded d120 kernel and the
qualified loaded PowerVR/PFSM pair. The preflight pins the running
kernel notes, stock EGL/GBM/DRI and Aquamarine, private payload,
dc9x00/PowerVR device roles and Laguna options. The loaded powervr and
clock-module build notes must match the pins of the installed
omamobile-rango-gpu-prep (`LOADED_NOTES` in `/usr/bin/rango-gpu-prep`),
which loads only the module files it pins: a signed gpu-prep package,
release or test, decides which modules qualify; any other module falls
back to the software session.
The Guard and boot image remain checked through the existing guarded
boot path. The profile does not bind or load drivers or write a frequency
minimum. A failed gate returns to SDDM before starting a compositor.

The UWSM arguments match the regular SDDM canary. The installed
start-hyprland owns the watchdog and launches the private Hyprland
binary via --path. The v2 cached upload env and Gallium preload are
set by the compositor wrapper. A session-private shell hook selects
the validated Vulkan Quickshell backend. The normal Omarchy startup
lock still applies. Select the stock Omarchy entry after ending the
experimental session to return to the software desktop.

For the initial on-device acceptance, log in normally, verify the
lock, unlock normally, then confirm physical TE, compositor/Quickshell
renderer and the unchanged original SHM test at 120 Hz. After logout,
verify stock Omarchy starts in software with the existing user manager.
Native 60 Hz with the watchdog was verified in the temporary canary.
The regular 120 Hz workload was gated by the lock before the mode request.
This package itself has only been checked offline.

Private Hyprland source and build inputs are described in Hyprland-BUILD.txt.
The private Mesa pair is the sealed strided cached-upload v2 archive
(SHA256 8b10e90d8ef7dd14f4a5c0550dbf57994b6ba7e47f75be44e7164b7005bcfb49).
Apply the cached-upload deltas in the order recorded in the d120 rebuild
manifest. No diagnostic trace preload is packaged.
