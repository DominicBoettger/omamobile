#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run rango-gpu-boot-prepare against a fake root, a stub modprobe that
binds fake sysfs devices, and a stub rango-session-default with the real
command's interface."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

here = Path(__file__).resolve().parent.parent
HELPER = here / "bin/rango-gpu-boot-prepare"
UNIT = here / "vendor/systemd/system/rango-gpu-boot-prepare.service"
MODPROBE_CONF = here / "vendor/modprobe.d/rango-gpu.conf"
BOOT = "cbd00000-1111-2222-3333-444444444444"
NOTES = b"fixture kernel notes"
SESSION = """#!/bin/sh
f="$RANGO_SESSION_ROOT/autologin"
case "$1" in
  status) printf 'Automatic login session: %s\\n' "$(cat "$f" 2>/dev/null)" ;;
  powervr) echo omarchy-rango-auto.desktop > "$f" ;;
  software) echo omarchy.desktop > "$f" ;;
  *) exit 2 ;;
esac
"""
# Binds the device a module drives, as the kernel would, unless told to fail.
MODPROBE = """#!/bin/sh
r="$RANGO_GPU_BOOT_ROOT"
echo "$@" >> "$r/modprobe-calls"
[ -f "$r/var/lib/rango-gpu-boot/attempt" ] && cp "$r/var/lib/rango-gpu-boot/attempt" "$r/attempt-seen"
[ "$1" = "$RANGO_TEST_FAIL" ] && { echo "modprobe: ERROR: could not insert '$1'"; exit 1; }
case "$1" in
  clk-lga-gpu-pf-state)
    [ -n "$RANGO_TEST_NO_CLOCK" ] || ln -s "$r/sys/bus/platform/drivers/google-lga-gpu-pf-state" \
      "$r/sys/bus/platform/devices/34813000.clock-controller/driver" ;;
  powervr)
    ln -s "$r/sys/bus/platform/drivers/powervr" "$r/sys/bus/platform/devices/34f00000.gpu/driver"
    [ -n "$RANGO_TEST_NO_RENDER" ] || { mkdir -p "$r/sys/class/drm/renderD128"
      ln -s "$r/sys/bus/platform/devices/34f00000.gpu" "$r/sys/class/drm/renderD128/device"; } ;;
esac
"""


class BootPrepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = root = Path(self.tmp.name)
        for name in ("proc/sys/kernel/random", "sys/kernel", "sys/class/drm",
                     "sys/bus/platform/devices/34f00000.gpu",
                     "sys/bus/platform/devices/34813000.clock-controller",
                     "sys/bus/platform/drivers/powervr", "sys/bus/platform/drivers/google-lga-gpu-pf-state",
                     "usr/share/omamobile/linux-omamobile-laguna", "var/lib/rango-gpu-boot"):
            (root / name).mkdir(parents=True)
        (root / "proc/sys/kernel/random/boot_id").write_text(BOOT + "\n")
        (root / "sys/kernel/notes").write_bytes(NOTES)
        (root / "usr/lib/firmware/updates/google").mkdir(parents=True)
        (root / "usr/lib/firmware/updates/google/rgx.fw.signed").write_text("fixture, never firmware")
        self.pair(hashlib.sha256(NOTES).hexdigest())
        for name, text in (("stub-session", SESSION), ("stub-modprobe", MODPROBE)):
            (root / name).write_text(text)
            (root / name).chmod(0o755)
        self.env = dict(os.environ, RANGO_GPU_BOOT_ROOT=str(root), RANGO_SESSION_ROOT=str(root),
                        RANGO_SESSION_DEFAULT=str(root / "stub-session"),
                        RANGO_GPU_MODPROBE=str(root / "stub-modprobe"))
        self.session("powervr")

    def tearDown(self):
        self.tmp.cleanup()

    def pair(self, notes):
        (self.root / "usr/share/omamobile/linux-omamobile-laguna/PAIR").write_text(
            "RELEASE=7.3.0-fixture\nNOTES_SHA256=%s\nBOOT_IMG_SHA256=00\nTAG=fixture\n" % notes)

    def session(self, which):
        subprocess.run([str(self.root / "stub-session"), which], check=True, env=self.env)

    def default(self):
        return (self.root / "autologin").read_text().strip()

    def run_helper(self, action, **extra):
        return subprocess.run([str(HELPER), action], capture_output=True, text=True,
                              env=dict(self.env, **extra), timeout=30)

    def calls(self):
        calls = self.root / "modprobe-calls"
        return calls.read_text().split() if calls.exists() else []

    def failure(self):
        return (self.root / "var/lib/rango-gpu-boot/last-failure").read_text()

    def attempt(self):
        return self.root / "var/lib/rango-gpu-boot/attempt"

    def assert_fallback(self, done, reason):
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("RANGO_GPU_BOOT_PREPARE=fallback reason=" + reason, done.stdout)
        self.assertEqual(self.default(), "omarchy.desktop")
        self.assertIn(f"boot_id={BOOT}", self.failure())
        self.assertIn("software_default=set", self.failure())
        self.assertFalse(self.attempt().exists())

    def test_condition_runs_only_for_the_powervr_default(self):
        self.assertEqual(self.run_helper("condition").returncode, 0)
        self.session("software")
        done = self.run_helper("condition")
        self.assertEqual(done.returncode, 1)
        self.assertIn("RANGO_GPU_BOOT_PREPARE=skipped default=omarchy.desktop", done.stdout)

    def test_condition_skips_a_fastboot_maintenance_round(self):
        (self.root / "run/rango-fastboot-native").mkdir(parents=True)
        (self.root / "run/rango-fastboot-native/root.json").write_text("{}")
        done = self.run_helper("condition")
        self.assertEqual(done.returncode, 1)
        self.assertIn("skipped fastboot-maintenance", done.stdout)

    def test_success_loads_the_clock_then_powervr(self):
        done = self.run_helper("prepare")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("RANGO_GPU_BOOT_PREPARE=ok", done.stdout)
        self.assertEqual(self.calls(), ["clk-lga-gpu-pf-state", "powervr"])
        self.assertEqual((self.root / "attempt-seen").read_text(), BOOT + "\n")
        self.assertFalse(self.attempt().exists())
        self.assertEqual(self.default(), "omarchy-rango-auto.desktop")
        self.assertEqual((self.root / "run/rango-gpu-boot/result").read_text(),
                         "result=ok render=/dev/dri/renderD128\n")

    def test_another_kernel_build_loads_nothing(self):
        self.pair("0" * 64)
        self.assert_fallback(self.run_helper("prepare"), "the running kernel is not the kernel package's build")
        self.assertEqual(self.calls(), [])

    def test_a_duplicate_notes_line_loads_nothing(self):
        right, wrong = hashlib.sha256(NOTES).hexdigest(), "0" * 64
        for first, second in ((right, wrong), (wrong, right), (right, right)):
            with self.subTest(first=first[:4], second=second[:4]):
                self.pair(first)
                with (self.root / "usr/share/omamobile/linux-omamobile-laguna/PAIR").open("a") as f:
                    f.write(f"NOTES_SHA256={second}\n")
                self.session("powervr")
                self.assert_fallback(self.run_helper("prepare"),
                                     "the kernel package's PAIR has no single NOTES_SHA256")
                self.assertEqual(self.calls(), [])

    def test_missing_firmware_falls_back_before_loading(self):
        (self.root / "usr/lib/firmware/updates/google/rgx.fw.signed").unlink()
        self.assert_fallback(self.run_helper("prepare"), "no google/rgx.fw.signed in the firmware path")
        self.assertEqual(self.calls(), [])

    def test_firmware_in_the_base_path_is_found(self):
        (self.root / "usr/lib/firmware/updates/google/rgx.fw.signed").unlink()
        (self.root / "usr/lib/firmware/google").mkdir(parents=True)
        (self.root / "usr/lib/firmware/google/rgx.fw.signed").write_text("fixture")
        self.assertEqual(self.run_helper("prepare").returncode, 0)

    def test_no_kernel_package_loads_nothing(self):
        (self.root / "usr/share/omamobile/linux-omamobile-laguna/PAIR").unlink()
        self.assert_fallback(self.run_helper("prepare"), "no kernel package pair")
        self.assertEqual(self.calls(), [])

    def test_a_running_modem_loads_nothing(self):
        (self.root / "sys/module/cpif").mkdir(parents=True)
        self.assert_fallback(self.run_helper("prepare"), "modem is not quiescent")
        self.assertEqual(self.calls(), [])

    def test_a_failed_modprobe_falls_back_once_and_persistently(self):
        done = self.run_helper("prepare", RANGO_TEST_FAIL="powervr")
        self.assert_fallback(done, "modprobe powervr exit 1")
        self.assertIn("could not insert 'powervr'", self.failure())
        # the next boot does not try again: the unit is skipped
        self.assertEqual(self.run_helper("condition").returncode, 1)
        # ExecStopPost after the failed start does nothing more
        self.assertEqual(self.run_helper("after", SERVICE_RESULT="exit-code").returncode, 0)

    def test_an_unbound_clock_stops_before_powervr(self):
        self.assert_fallback(self.run_helper("prepare", RANGO_TEST_NO_CLOCK="1"),
                             "the PFSM clock provider did not bind")
        self.assertEqual(self.calls(), ["clk-lga-gpu-pf-state"])

    def test_no_render_node_falls_back(self):
        self.assert_fallback(self.run_helper("prepare", RANGO_TEST_NO_RENDER="1"),
                             "PowerVR registered no render node")

    def test_a_stale_attempt_of_another_boot_means_no_attempt(self):
        self.attempt().write_text("dead0000-1111-2222-3333-444444444444\n")
        self.assert_fallback(self.run_helper("prepare"), "interrupted earlier attempt boot_id=dead0000")
        self.assertEqual(self.calls(), [])

    def test_an_attempt_of_this_boot_is_not_repeated(self):
        self.attempt().write_text(BOOT + "\n")
        self.assert_fallback(self.run_helper("prepare"), "second attempt in the same boot")
        self.assertEqual(self.calls(), [])

    def test_a_timeout_falls_back_in_exec_stop_post(self):
        # systemd killed prepare: the attempt of this boot is still there
        self.attempt().write_text(BOOT + "\n")
        self.assert_fallback(self.run_helper("after", SERVICE_RESULT="timeout"), "unit result timeout")

    def test_after_a_success_nothing_happens_at_shutdown(self):
        self.assertEqual(self.run_helper("after", SERVICE_RESULT="success").returncode, 0)
        self.assertEqual(self.default(), "omarchy-rango-auto.desktop")

    def test_unit_orders_before_the_display_manager_with_a_short_timeout(self):
        unit = UNIT.read_text()
        self.assertIn("Before=display-manager.service omamobile-modem.service", unit)
        self.assertIn("TimeoutStartSec=60", unit)
        self.assertIn("StateDirectory=rango-gpu-boot", unit)
        self.assertIn("ExecStopPost=/usr/lib/omamobile/rango-gpu-boot-prepare after", unit)
        # missing firmware is a fallback with a reason, not a silent skip
        self.assertNotIn("ConditionPathExists", unit)
        self.assertNotIn("\n[Install]", unit)

    def test_alias_autoload_is_off_for_both_drivers(self):
        lines = MODPROBE_CONF.read_text().splitlines()
        self.assertIn("blacklist powervr", lines)
        self.assertIn("blacklist clk_lga_gpu_pf_state", lines)
        self.assertFalse(any(line.startswith("install ") for line in lines))

    def test_no_driver_options(self):
        # The kernel series from K2 on has the released settings as its
        # behaviour; the removed parameters must not come back here.
        lines = MODPROBE_CONF.read_text().splitlines()
        self.assertFalse(any(line.startswith("options ") for line in lines))


if __name__ == "__main__":
    unittest.main()
