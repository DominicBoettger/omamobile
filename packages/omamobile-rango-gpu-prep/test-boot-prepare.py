#!/usr/bin/env python3
"""Run rango-gpu-boot-prepare against a fake root, the real
rango-session-default and a stub rango-gpu-prep."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

here = Path(__file__).resolve().parent
HELPER = here / "payload/rango-gpu-boot-prepare"
SESSION = here.parent / "omamobile-rango-autologin/rango-session-default"
BOOT = "cbd00000-1111-2222-3333-444444444444"
STUB = """#!/bin/sh
echo "$@" >> "$RANGO_TEST_ROOT/prep-calls"
[ -n "$RANGO_TEST_SLEEP" ] && sleep "$RANGO_TEST_SLEEP"
[ -f "$RANGO_TEST_ROOT/var/lib/omamobile-vendor/gpu/attempt" ] && cp "$RANGO_TEST_ROOT/var/lib/omamobile-vendor/gpu/attempt" "$RANGO_TEST_ROOT/attempt-seen"
echo "checking"; echo "${RANGO_TEST_MESSAGE:-prepared}"
exit ${RANGO_TEST_RC:-0}
"""


class BootPrepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "proc/sys/kernel/random").mkdir(parents=True)
        (self.root / "proc/sys/kernel/random/boot_id").write_text(BOOT + "\n")
        fw = self.root / "var/lib/omamobile-vendor/gpu"
        fw.mkdir(parents=True)
        fw.chmod(0o700)
        (fw / "rgx.fw.signed").write_text("fixture, never firmware")
        (fw / "rgx.fw.signed").chmod(0o600)
        stub = self.root / "stub-prep"
        stub.write_text(STUB)
        stub.chmod(0o755)
        self.env = dict(os.environ, RANGO_GPU_BOOT_ROOT=str(self.root), RANGO_GPU_BOOT_OWNER=str(os.getuid()),
                        RANGO_GPU_PREP=str(stub), RANGO_SESSION_DEFAULT=str(SESSION),
                        RANGO_TEST_ROOT=str(self.root))
        self.session("powervr")

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, which):
        subprocess.run([str(SESSION), which], check=True, capture_output=True,
                       env=dict(self.env, RANGO_SESSION_ROOT=str(self.root)))

    def default(self):
        out = subprocess.run([str(SESSION), "status"], check=True, capture_output=True, text=True,
                             env=dict(self.env, RANGO_SESSION_ROOT=str(self.root))).stdout
        return out.strip().split(": ", 1)[1]

    def run_helper(self, action, **extra):
        return subprocess.run([str(HELPER), action], capture_output=True, text=True,
                              env=dict(self.env, **extra), timeout=30)

    def failure(self):
        return (self.root / "var/lib/omamobile-vendor/gpu/last-failure").read_text()

    def attempt(self):
        return self.root / "var/lib/omamobile-vendor/gpu/attempt"

    def test_condition_runs_only_for_the_powervr_default(self):
        self.assertEqual(self.run_helper("condition").returncode, 0)
        self.session("software")
        done = self.run_helper("condition")
        self.assertEqual(done.returncode, 1)
        self.assertIn("RANGO_GPU_BOOT_PREPARE=skipped default=omarchy.desktop", done.stdout)

    def test_condition_skips_a_fastboot_maintenance_round(self):
        (self.root / "run/rango-fastboot-native").mkdir(parents=True)
        (self.root / "run/rango-fastboot-native/root.json").write_text("{}")
        self.assertEqual(self.run_helper("condition").returncode, 1)

    def test_success_marks_the_attempt_and_removes_it(self):
        done = self.run_helper("prepare")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("RANGO_GPU_BOOT_PREPARE=ok", done.stdout)
        self.assertEqual((self.root / "attempt-seen").read_text(), BOOT + "\n")
        self.assertFalse(self.attempt().exists())
        self.assertIn("prepare --firmware " + str(self.root) + "/var/lib/omamobile-vendor/gpu/rgx.fw.signed",
                      (self.root / "prep-calls").read_text())
        self.assertEqual(self.default(), "omarchy-rango-auto.desktop")
        self.assertEqual((self.root / "run/rango-gpu-prep/boot-prepare").read_text(), "result=ok\n")

    def test_a_failed_prepare_falls_back_once_and_persistently(self):
        done = self.run_helper("prepare", RANGO_TEST_RC="1", RANGO_TEST_MESSAGE="Rango GPU prep: modem is not quiescent")
        self.assertEqual(done.returncode, 1)
        self.assertIn("fallback reason=rango-gpu-prep exit 1: Rango GPU prep: modem is not quiescent", done.stdout)
        self.assertEqual(self.default(), "omarchy.desktop")
        self.assertIn(f"boot_id={BOOT}", self.failure())
        self.assertIn("software_default=set", self.failure())
        self.assertFalse(self.attempt().exists())
        # the next boot does not try again: the unit is skipped
        self.assertEqual(self.run_helper("condition").returncode, 1)
        # ExecStopPost after the failed start does nothing more
        self.assertEqual(self.run_helper("after", SERVICE_RESULT="exit-code").returncode, 0)

    def test_a_stale_attempt_of_another_boot_means_no_attempt(self):
        self.attempt().write_text("dead0000-1111-2222-3333-444444444444\n")
        done = self.run_helper("prepare")
        self.assertEqual(done.returncode, 1)
        self.assertIn("interrupted earlier attempt boot_id=dead0000", done.stdout)
        self.assertFalse((self.root / "prep-calls").exists())
        self.assertEqual(self.default(), "omarchy.desktop")
        self.assertFalse(self.attempt().exists())

    def test_an_attempt_of_this_boot_is_not_repeated(self):
        self.attempt().write_text(BOOT + "\n")
        done = self.run_helper("prepare")
        self.assertIn("second attempt in the same boot", done.stdout)
        self.assertFalse((self.root / "prep-calls").exists())

    def test_firmware_with_a_loose_mode_is_not_used(self):
        (self.root / "var/lib/omamobile-vendor/gpu/rgx.fw.signed").chmod(0o644)
        done = self.run_helper("prepare")
        self.assertIn("fallback reason=firmware owner or mode", done.stdout)
        self.assertFalse((self.root / "prep-calls").exists())
        self.assertEqual(self.default(), "omarchy.desktop")

    def test_a_timeout_falls_back_in_exec_stop_post(self):
        # systemd killed prepare: the attempt of this boot is still there
        self.attempt().write_text(BOOT + "\n")
        done = self.run_helper("after", SERVICE_RESULT="timeout")
        self.assertEqual(done.returncode, 1)
        self.assertIn("fallback reason=unit result timeout", done.stdout)
        self.assertEqual(self.default(), "omarchy.desktop")
        self.assertFalse(self.attempt().exists())

    def test_after_a_success_nothing_happens_at_shutdown(self):
        self.assertEqual(self.run_helper("after", SERVICE_RESULT="success").returncode, 0)
        self.assertEqual(self.default(), "omarchy-rango-auto.desktop")

    def test_the_record_holds_no_firmware_bytes(self):
        self.run_helper("prepare", RANGO_TEST_RC="3")
        self.assertNotIn("fixture, never firmware", self.failure())

    def test_unit_orders_before_the_display_manager_with_a_short_timeout(self):
        unit = (here / "payload/rango-gpu-boot-prepare.service").read_text()
        self.assertIn("Before=display-manager.service omamobile-modem.service", unit)
        self.assertIn("TimeoutStartSec=60", unit)
        self.assertIn("ExecStopPost=/usr/lib/omamobile/rango-gpu-prep/rango-gpu-boot-prepare after", unit)


if __name__ == "__main__":
    unittest.main()
