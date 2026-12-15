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
import unittest.mock

here = Path(__file__).resolve().parent.parent
TOOL = here / "bin/rango-sleep-alarm"
SYSTEMD = here / "vendor/systemd"
T0 = 1800000000
SPEED = 20


class Clock(threading.Thread):
    """Plays the kernel behind the files of the fake root."""

    def __init__(self, root, fires=True):
        super().__init__(daemon=True)
        self.root, self.fires = root, fires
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
        # The thread writes wakealarm only to take back a fired alarm, while
        # the tool waits for that. Any other write would race with the tool's.
        fired = None
        while not self.stop:
            text = (self.rtc / "wakealarm").read_text()
            value = text.strip()
            if text and value != self.seen:     # no text: the tool is writing
                self.writes.append(value)
                self.seen, fired = value, None
            if int(value or 0) and fired is None and self.fires and self.now() >= int(value):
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
        (self.root / "proc/sys/kernel/random").mkdir(parents=True)
        (self.root / "proc/sys/kernel/random/boot_id").write_text("b1\n")
        (self.root / "sys/power/state").write_text("freeze mem\n")
        (rtc / "name").write_text("da9188-rtc da9188-rtc.5.auto\n")
        (rtc / "wakealarm").write_text("\n")
        (rtc / "device/power/wakeup").write_text("enabled\n")
        self.rtc, self.run_dir = rtc, self.root / "run/omamobile"
        # systemctl service-watchdogs [yes|no], with a log and a fault to order
        self.dogs, self.dog_log = self.root / "dogs", self.root / "dog-log"
        self.dogs.write_text("yes\n")
        self.systemctl = self.root / "systemctl"
        self.systemctl.write_text(f"""#!/bin/sh
[ "$1" = service-watchdogs ] || exit 9
[ -e {self.root}/dog-fault ] && exit 1
[ -n "$2" ] || exec cat {self.dogs}
echo "$2 $(cat {self.rtc}/wakealarm)" >> {self.dog_log}
echo "$2" > {self.dogs}
""")
        self.systemctl.chmod(0o755)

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
                           env={"RANGO_SLEEP_ROOT": str(self.root), "RANGO_SLEEP_POLL": "0.005",
                                "RANGO_SLEEP_SYSTEMCTL": str(self.systemctl), "PATH": os.environ["PATH"]})
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        if not ok:
            self.assertIn("no sleep: ", r.stderr)
        return r.stdout + r.stderr

    def test_arm_proves_once_then_sets_90_seconds(self):
        c = self.clock()
        out = self.call("arm")
        self.assertIn("raised interrupt 412 (4 to 5)", out)
        self.assertIn("in 90 s", out)
        self.assertEqual(len(c.writes), 2)
        self.assertEqual(int(self.rtc.joinpath("wakealarm").read_text()), int(c.writes[1]))
        self.assertIn("(412, 5)", self.call("disarm"))
        time.sleep(0.05)
        self.assertEqual(c.read("wakealarm"), "0")
        self.assertFalse((self.run_dir / "rango-sleep-alarm").exists())
        self.assertNotIn("test alarm", self.call("arm"))

    def test_a_fired_alarm_is_not_cleared_again(self):
        c = self.clock()
        self.call("arm")
        time.sleep(90 / SPEED + 0.3)
        writes = len(c.writes)
        self.assertIn("(412, 6)", self.call("disarm"))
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
        self.assertEqual((self.rtc / "wakealarm").read_text().strip(), "0")

    def test_an_alarm_that_does_not_stay_is_refused(self):
        self.run_dir.mkdir(parents=True)
        (self.run_dir / "rango-sleep-alarm-proven").write_text("b1 412 4\n")
        (self.rtc / "wakealarm").unlink()
        (self.rtc / "wakealarm").symlink_to("/dev/null")
        c = Clock(self.root)
        self.assertIn("the alarm reads 0", self.call("arm", ok=False))
        self.assertEqual(c.count, 4)

    def load(self):
        """The tool's functions, on the fake root, to cut in between two steps."""
        code = {"__name__": "tool"}
        with unittest.mock.patch.dict(os.environ, RANGO_SLEEP_ROOT=str(self.root), RANGO_SLEEP_POLL="0.005",
                                      RANGO_SLEEP_SYSTEMCTL=str(self.systemctl)):
            exec(compile(TOOL.read_text(), str(TOOL), "exec"), code)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        return code

    def test_an_alarm_set_by_another_in_the_same_second_stays(self):
        # the other program is first: the kernel answers EBUSY and the alarm is theirs
        tool, real = self.load(), Path.write_text
        (self.root / "sys/class/rtc/rtc0/since_epoch").write_text(f"{T0}\n")

        def busy(path, text):
            if path.name == "wakealarm":
                real(path, f"{T0 + 90}\n")
                raise OSError(16, "Device or resource busy")
            return real(path, text)
        with unittest.mock.patch.object(Path, "write_text", busy), self.assertRaises(OSError):
            tool["set_alarm"](self.rtc, 90)
        self.assertFalse((self.run_dir / "rango-sleep-alarm").exists())
        tool["disarm"](self.rtc)
        self.assertEqual((self.rtc / "wakealarm").read_text(), f"{T0 + 90}\n")

    def test_no_note_of_ours_clears_nothing(self):
        self.run_dir.mkdir(parents=True)
        Clock(self.root)
        for note in ("", "junk\n", f"{T0 + 91}\n"):
            with self.subTest(note):
                (self.run_dir / "rango-sleep-alarm").write_text(note)
                (self.rtc / "wakealarm").write_text(f"{T0 + 90}\n")
                self.call("disarm")
                self.assertEqual((self.rtc / "wakealarm").read_text(), f"{T0 + 90}\n")

    def test_the_interrupt_must_stay_and_count_up(self):
        # gone, replaced, fallen back or too early, each with the alarm gone
        for irqs, t in (([(412, 10), None], 9), ([(412, 10), (413, 11)], 9), ([(412, 10), (412, 9)], 9),
                        ([(412, 10), (412, 10)], 9), ([(412, 10), (412, 11)], 0)):
            with self.subTest(irqs=irqs, t=t):
                tool = self.load()
                seen = iter(irqs + [irqs[-1]] * 9999)
                tool.update(interrupts=lambda: next(seen), now=lambda rtc: T0 + t, PROOF_WAIT_S=0.05,
                            set_alarm=lambda rtc, s: T0 + s)
                with self.assertRaises(SystemExit):
                    tool["prove"](self.rtc)
                self.assertFalse((self.run_dir / "rango-sleep-alarm-proven").exists())

    def test_the_tested_interrupt_is_checked_after_the_alarm_is_set(self):
        (self.rtc / "since_epoch").write_text(f"{T0}\n")
        for after in ((413, 11), (412, 0), None):
            with self.subTest(after):
                tool, real = self.load(), os.sync
                (self.rtc / "wakealarm").write_text("\n")
                (self.run_dir / "rango-sleep-alarm-proven").write_text("b1 412 10\n")
                irq = [(412, 10)]
                tool["interrupts"] = lambda: irq[0]

                def sync():
                    irq[0] = after
                with unittest.mock.patch.object(os, "sync", sync), self.assertRaises(SystemExit):
                    tool["arm"]()
                self.assertFalse(self.dog_log.exists())
                tool["disarm"](self.rtc)
                self.assertEqual(int(self.rtc.joinpath("wakealarm").read_text()), 0)

    def test_service_watchdogs_rest_last_and_come_back_first(self):
        self.clock()
        self.call("arm")
        alarm = self.rtc.joinpath("wakealarm").read_text()
        self.assertEqual(self.dog_log.read_text(), f"no {alarm}")
        self.call("disarm")
        self.assertEqual(self.dog_log.read_text(), f"no {alarm}yes {alarm}")
        self.call("disarm")
        self.assertEqual(self.dog_log.read_text(), f"no {alarm}yes {alarm}")

    def test_service_watchdogs_that_were_off_stay_off(self):
        self.clock()
        self.dogs.write_text("no\n")
        self.call("arm")
        self.call("disarm")
        self.assertFalse(self.dog_log.exists())

    def test_a_refused_sleep_leaves_the_service_watchdogs_alone(self):
        self.clock(fires=False)
        self.call("arm", ok=False)
        self.call("disarm")
        self.assertFalse(self.dog_log.exists())

    def test_faults_of_either_part_do_not_keep_the_other(self):
        self.clock()
        fault = self.root / "dog-fault"
        fault.touch()
        self.assertIn("returned non-zero", self.call("arm", ok=False))
        fault.unlink()
        self.call("arm")
        # systemctl fails: the alarm is taken back, the note stays for the next try
        fault.touch()
        tool = self.load()
        with unittest.mock.patch("sys.argv", ["x", "disarm"]), self.assertRaises(subprocess.CalledProcessError):
            tool["main"]()
        self.assertEqual(int(self.rtc.joinpath("wakealarm").read_text()), 0)
        fault.unlink()
        # the clock fails: the watchdogs are back before that
        tool["clock"] = unittest.mock.Mock(side_effect=OSError(5, "EIO"))
        with unittest.mock.patch("sys.argv", ["x", "disarm"]), self.assertRaises(OSError):
            tool["main"]()
        self.assertEqual(self.dogs.read_text(), "yes\n")

    def test_the_note_of_the_test_has_to_fit(self):
        self.clock()
        self.call("arm")
        note = self.run_dir / "rango-sleep-alarm-proven"
        self.assertEqual(note.read_text(), "b1 412 5\n")
        self.assertNotIn("test alarm", self.call("arm"))
        for text in ("yes\n", "", "b0 412 5\n", "b1 411 5\n", "b1 412 99\n"):
            with self.subTest(text):
                note.write_text(text)
                self.assertIn("test alarm", self.call("arm"))

    def test_only_one_line_of_its_own(self):
        tool, head = self.load(), "  CPU0 CPU1\n"
        one = "412:  3  4  cpm-irq  0 Edge  da9188-rtc\n"
        for text, want in ((head + one, (412, 7)), (head + one + one.replace("412", "413"), None), (head, None),
                           (head + one.replace("da9188-rtc", "da9188-rtc, other"), None),
                           (head + one.replace("da9188-rtc", "other, da9188-rtc"), None),
                           (head + one.replace("da9188-rtc", "da9188-rtc2"), None)):
            with self.subTest(text):
                (self.root / "proc/interrupts").write_text(text)
                self.assertEqual(tool["interrupts"](), want)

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
                ("proc/interrupts", "  CPU0\n 11: 9 GICv3 30 Level arch_timer\n", "no interrupt of its own"),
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
        text = (SYSTEMD / "system/systemd-suspend.service.d/10-omamobile-rango-alarm.conf").read_text()
        s = [x for x in text.splitlines() if x and x[0] not in "#["]
        # no "-" or "+" in front: a failure has to stop the sleep
        self.assertEqual(s, ["ExecStartPre=/usr/lib/omamobile/rango-sleep-alarm arm",
                             "ExecStopPost=/usr/lib/omamobile/rango-sleep-alarm disarm"])

    def test_installed(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([here / "install", d], check=True, capture_output=True)
            lib = Path(d, "usr/lib")
            self.assertEqual(stat.S_IMODE((lib / "omamobile/rango-sleep-alarm").stat().st_mode), 0o755)
            for f in ("sleep.conf.d/10-omamobile.conf",
                      "system/systemd-suspend.service.d/10-omamobile-rango-alarm.conf"):
                self.assertEqual((lib / "systemd" / f).read_bytes(), (SYSTEMD / f).read_bytes())


if __name__ == "__main__":
    unittest.main()
