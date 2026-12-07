#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Classify panel activity during one Rango PowerVR startup."""
from dataclasses import dataclass
import argparse
import os
import select
import signal
from pathlib import Path
import subprocess
import time

EXE = Path("/usr/lib/omamobile/rango-powervr-session/Hyprland")
DRM = Path("/sys/class/drm")
SYSFS = DRM / "card0/device"
DSI = (DRM / "card0-DSI-1", DRM / "card0-DSI-2")


@dataclass(frozen=True)
class Sample:
    when: float
    pid: int
    start_ticks: int
    enabled: tuple[bool, bool]
    te: tuple[int, int]

    @property
    def identity(self):
        return self.pid, self.start_ticks, self.enabled


def classify(samples):
    if not samples or not any(samples[-1].enabled):
        return "inconclusive"
    current = samples[-1]
    stable = [current]
    for previous in reversed(samples[:-1]):
        if previous.identity != current.identity or stable[-1].when - previous.when > 1.5:
            break
        stable.append(previous)
    stable.reverse()
    if any(b < a for first, last in zip(stable, stable[1:])
           for a, b in zip(first.te, last.te, strict=True)):
        return "inconclusive"
    if len(stable) >= 4 and all(
        any(on and b > a for on, a, b in zip(current.enabled, first.te, last.te, strict=True))
        for first, last in zip(stable[-4:], stable[-3:])
    ):
        return "advancing"
    for item in reversed(stable):
        if item.te != current.te:
            break
        if current.when - item.when >= 8:
            return "stalled"
    return "inconclusive"


def compositor():
    result = subprocess.run(
        ["/usr/bin/pgrep", "-u", str(os.getuid()), "-x", "Hyprland"],
        capture_output=True, text=True, timeout=1, check=False,
    )
    pids = result.stdout.split()
    if result.returncode or len(pids) != 1:
        raise ValueError("expected one compositor for the login user")
    pid = int(pids[0])
    path = Path("/proc") / str(pid)
    if Path(os.readlink(path / "exe")) != EXE:
        raise ValueError("expected the PowerVR compositor")
    fields = (path / "stat").read_text().rsplit(")", 1)[1].split()
    return pid, int(fields[19])


def sample():
    identity = compositor()
    before = tuple((path / "dpms").read_text().strip() for path in DSI)
    te = tuple(map(int, (SYSFS / "te_counts").read_text().split()))
    after = tuple((path / "dpms").read_text().strip() for path in DSI)
    if (len(te) != 2 or any(count < 0 for count in te) or before != after or
            any(state not in ("On", "Off") for state in before) or compositor() != identity):
        raise ValueError("display or compositor changed during sample")
    return Sample(time.monotonic(), *identity, tuple(state == "On" for state in before), te)


def process_stat(pid):
    fields = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    return int(fields[1]), int(fields[19])


def sibling_pidfd(pid, parent):
    pidfd = os.pidfd_open(pid)
    try:
        ppid, start = process_stat(pid)
        if ppid != parent or os.getppid() != parent:
            raise ValueError("launcher is not the observer's sibling")
    except (ValueError, OSError):
        os.close(pidfd)
        raise
    return pidfd, start


def observe(end, launcher_fd=None, launcher_start=0, parent=None):
    launcher = select.poll()
    if launcher_fd is not None:
        launcher.register(launcher_fd, select.POLLIN)
    samples = []
    observed_active = None
    last_identity = None
    while time.monotonic() < end:
        if launcher_fd is not None and (launcher.poll(0) or os.getppid() != parent):
            return "launcher-exited", 43
        try:
            observation = sample()
            if observation.start_ticks < launcher_start:
                raise ValueError("stale compositor")
            if observation.identity != last_identity:
                last_identity = observation.identity
                print(f"RANGO_DISPLAY_SAMPLE pid={observation.pid} dpms={observation.enabled}", flush=True)
            samples.append(observation)
        except (ValueError, OSError, subprocess.SubprocessError):
            samples.clear()
        verdict = classify(samples)
        if verdict == "advancing":
            active = samples[-1]
            observed_active = (active.pid, active.start_ticks)
        if verdict == "stalled":
            if launcher_fd is None:
                return verdict, 42
            if os.getppid() != parent or launcher.poll(0):
                return "launcher-exited", 43
            try:
                signal.pidfd_send_signal(launcher_fd, signal.SIGTERM)
            except OSError:
                return "stop-undelivered", 44
            if not launcher.poll(7000):
                return "stop-timeout", 44
            return "stalled-launcher-stopped", 42
        time.sleep(0.5)
    if classify(samples) == "advancing":
        return "advancing", 0
    if samples and observed_active is not None:
        last = samples[-1]
        if (not any(last.enabled) and
                (last.pid, last.start_ticks) == observed_active):
            return "advancing-before-dpms-off", 0
    return "inconclusive", 43


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=20, choices=range(12, 31))
    parser.add_argument("--launcher-pid", type=int)
    args = parser.parse_args()
    end = time.monotonic() + args.seconds
    if args.launcher_pid is None:
        verdict, status = observe(end)
    else:
        parent = os.getppid()
        try:
            fd, start = sibling_pidfd(args.launcher_pid, parent)
        except (ValueError, OSError):
            print("launcher-unavailable", flush=True)
            return 43
        try:
            verdict, status = observe(end, fd, start, parent)
        finally:
            os.close(fd)
    print(f"RANGO_DISPLAY_VERDICT {verdict}", flush=True)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
