#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run rango-sleep-alarm against a fake root whose clock behaves like the
kernel's: wakealarm refuses a second alarm, an alarm raises the interrupt
and is taken back a moment later. The fake clock runs 20 times as fast."""
import configparser
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import threading
import time
import unittest

here = Path(__file__).resolve().parent.parent
TOOL = here / "bin/rango-sleep-alarm"
SYSTEMD = here / "vendor/systemd"
T0 = 1800000000
SPEED = 20


class Clock(threading.Thread):
    """Plays the kernel behind the files of the fake root."""

    def __init__(self, root, fires=True, confirms=True):
        super().__init__(daemon=True)
        self.root, self.fires, self.confirms = root, fires, confirms
        self.rtc = root / "sys/class/rtc/rtc0"
        self.count, self.writes, self.stop = 4, [], False
        self.t = time.monotonic()
        self.seen = self.read("wakealarm")
        self.tick()

    def read(self, name):
        return (self.rtc / name).read_text().strip()

    def put(self, path, text):
        new = path.with_name(path.name + ".new")
        new.write_text(text)
        new.rename(path)

    def now(self):
        return T0 + int((time.monotonic() - self.t) * SPEED)

    def tick(self):
        self.put(self.rtc / "since_epoch", f"{self.now()}\n")
        self.put(self.root / "proc/interrupts",
                 "           CPU0       CPU1\n"
                 f" 11:        900        800     GICv3  30 Level     arch_timer\n"
                 f"412:          {self.count}          0   cpm-irq   0 Edge      da9188-rtc\n"
                 "IPI0:         5          6       Rescheduling interrupts\n")

    def run(self):
        fired = None
        while not self.stop:
            value = self.read("wakealarm")
            if value != self.seen:
                self.writes.append(value)
                if value == "0" or not self.confirms:
                    value = ""
                    self.put(self.rtc / "wakealarm", "\n")
                self.seen = value
            if value and fired is None and self.fires and self.now() >= int(value):
                self.count += 1
                fired = time.monotonic()
            self.tick()
            if fired and time.monotonic() > fired + 0.05:
                self.put(self.rtc / "wakealarm", "\n")
                self.seen, fired = "", None
            time.sleep(0.002)


class SleepAlarm(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        rtc = self.root / "sys/class/rtc/rtc0"
        (rtc / "device/power").mkdir(parents=True)
        (self.root / "sys/power").mkdir(parents=True)
        (self.root / "proc").mkdir()
        (self.root / "sys/power/state").write_text("freeze mem\n")
        (rtc / "name").write_text("da9188-rtc da9188-rtc.5.auto\n")
        (rtc / "wakealarm").write_text("\n")
        (rtc / "device/power/wakeup").write_text("enabled\n")
        self.rtc, self.run_dir = rtc, self.root / "run/omamobile"

    def clock(self, **kw):
        c = Clock(self.root, **kw)
        c.start()

        def end():
            c.stop = True
            c.join()
        self.addCleanup(end)
        return c

    def call(self, *args, ok=True):
        r = subprocess.run([TOOL, *args], capture_output=True, text=True, timeout=30,
                           env={"RANGO_SLEEP_ROOT": str(self.root), "RANGO_SLEEP_POLL": "0.005"})
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        if not ok:
            self.assertIn("no sleep: ", r.stderr)
        return r.stdout + r.stderr

    def test_arm_proves_once_then_sets_90_seconds(self):
        c = self.clock()
        out = self.call("arm")
        self.assertIn("raised its interrupt (4 to 5)", out)
        self.assertIn("in 90 s", out)
        self.assertEqual(len(c.writes), 2)
        self.assertEqual(int(self.rtc.joinpath("wakealarm").read_text()), int(c.writes[1]))
        self.assertIn("5 interrupts so far", self.call("disarm"))
        time.sleep(0.05)
        self.assertEqual(c.read("wakealarm"), "")
        self.assertFalse((self.run_dir / "rango-sleep-alarm").exists())
        self.assertNotIn("test alarm", self.call("arm"))

    def test_a_fired_alarm_is_not_cleared_again(self):
        c = self.clock()
        self.call("arm")
        time.sleep(90 / SPEED + 0.3)
        writes = len(c.writes)
        self.assertIn("6 interrupts so far", self.call("disarm"))
        time.sleep(0.05)
        self.assertEqual(len(c.writes), writes)

    def test_leftover_of_our_own_is_taken_back(self):
        self.clock()
        self.call("arm")
        self.assertIn("in 90 s", self.call("arm"))

    def test_no_interrupt_no_sleep(self):
        self.clock(fires=False)
        self.assertIn("raised no interrupt", self.call("arm", ok=False))
        self.assertFalse((self.run_dir / "rango-sleep-alarm-proven").exists())
        self.call("disarm")
        time.sleep(0.05)
        self.assertEqual((self.rtc / "wakealarm").read_text().strip(), "")

    def test_an_alarm_that_does_not_stay_is_refused(self):
        self.run_dir.mkdir(parents=True)
        (self.run_dir / "rango-sleep-alarm-proven").write_text("yes\n")
        (self.rtc / "wakealarm").unlink()
        (self.rtc / "wakealarm").symlink_to("/dev/null")
        c = Clock(self.root)
        self.assertIn("the alarm reads 0", self.call("arm", ok=False))
        self.assertEqual(c.count, 4)

    def test_foreign_alarm_stays(self):
        (self.rtc / "wakealarm").write_text(f"{T0 + 4000}\n")
        c = self.clock()
        self.assertIn("another program", self.call("arm", ok=False))
        self.call("disarm")
        time.sleep(0.05)
        self.assertEqual((c.writes, c.read("wakealarm")), ([], str(T0 + 4000)))

    def test_missing_parts(self):
        Clock(self.root)
        for path, text, why in (
                ("sys/class/rtc/rtc0/name", "rtc-test rtc-test.0\n", "clock is missing"),
                ("sys/class/rtc/rtc0/device/power/wakeup", "disabled\n", "may not wake"),
                ("sys/power/state", "mem\n", "no s2idle"),
                ("proc/interrupts", "  CPU0\n 11: 9 GICv3 30 Level arch_timer\n", "has no interrupt"),
                ("sys/class/rtc/rtc0/since_epoch", "junk\n", "invalid literal")):
            with self.subTest(why):
                p = self.root / path
                old = p.read_text()
                p.write_text(text)
                self.assertIn(why, self.call("arm", ok=False))
                p.write_text(old)
        (self.rtc / "wakealarm").unlink()
        self.assertIn("has no alarm", self.call("arm", ok=False))

    def test_no_clock_at_all(self):
        (self.rtc / "name").write_text("x y\n")
        self.call("disarm")
        self.call(ok=False)
        self.call("arm", "now", ok=False)


class Settings(unittest.TestCase):
    def conf(self, path):
        c = configparser.ConfigParser(strict=True)
        c.optionxform = str
        c.read_string((SYSTEMD / path).read_text())
        return c

    def test_sleep_is_off_and_never_deep(self):
        self.assertEqual(dict(self.conf("sleep.conf.d/10-omamobile.conf")["Sleep"]), {
            "AllowSuspend": "no", "SuspendState": "freeze", "MemorySleepMode": "s2idle",
            "AllowHibernation": "no", "AllowHybridSleep": "no", "AllowSuspendThenHibernate": "no"})

    def test_the_alarm_stands_before_the_sleep(self):
        s = self.conf("system/systemd-suspend.service.d/10-omamobile-rango-alarm.conf")["Service"]
        # no "-" or "+" in front: a failure has to stop the sleep
        self.assertEqual(dict(s), {"ExecStartPre": "/usr/lib/omamobile/rango-sleep-alarm arm",
                                   "ExecStopPost": "/usr/lib/omamobile/rango-sleep-alarm disarm"})

    def test_installed(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([here / "install", d], check=True, capture_output=True)
            lib = Path(d, "usr/lib")
            self.assertEqual(stat.S_IMODE((lib / "omamobile/rango-sleep-alarm").stat().st_mode), 0o755)
            for f in ("sleep.conf.d/10-omamobile.conf",
                      "system/systemd-suspend.service.d/10-omamobile-rango-alarm.conf",
                      "system/service.d/10-omamobile-rango-sleep-watchdog.conf"):
                self.assertEqual((lib / "systemd" / f).read_bytes(), (SYSTEMD / f).read_bytes())


if __name__ == "__main__":
    unittest.main()
