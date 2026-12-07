#!/usr/bin/env python3
"""Exercise the actual prep program with fake kernel state and fake loads."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import hashlib
from pathlib import Path
import fcntl
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
loader = SourceFileLoader("prep", str(here / "payload/rango-gpu-prep"))
spec = spec_from_loader("prep", loader)
prep = module_from_spec(spec)
loader.exec_module(prep)
BOOT = "cbd00000-1111-2222-3333-444444444444"
FW = b"fixture, never firmware"
STOCK = b"stock note"
DEPS = {name: name.encode() + b" dependency" for name in prep.DEPENDENCY_NOTES}
NOTES = {name: name.encode() + b" paired note" for name in prep.LOADED_NOTES}


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Mock(prep.Machine):
    def __init__(self, path):
        super().__init__(path)
        self.calls = []
        self.failure = None
        self.firmware_seen = None

    def write(self, path, value):
        file = self.path(path)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(value)

    def native(self):
        return True

    def release(self):
        return prep.RELEASE

    def command(self, *args):
        if args[:2] == ("/usr/bin/findmnt", "-nro"):
            return "tmpfs" if args[-1] == "/run" else "/dev/sda35 ext4"
        if args[0] == "/usr/bin/systemctl":
            return "active" if self.failure == args[-1] else "inactive"
        if args[0] == "/usr/bin/modinfo":
            return prep.RELEASE + " SMP preempt mod_unload aarch64"
        self.calls.append(args)
        if args[0] == "/usr/bin/rmmod":
            shutil.rmtree(self.path("/sys/module/powervr"))
        if self.failure == args[0]:
            raise subprocess.CalledProcessError(1, args)
        if args[0] == "/usr/bin/modprobe":
            for name, note in DEPS.items():
                self.write(prep.module_note(name), b"wrong" if self.failure == "deps" else note)
        return ""

    def char_device(self, path):
        return self.path(path).is_file()

    def set_search(self, value):
        self.calls.append(("fw-search", value))
        if not value and self.failure == "restore":
            raise OSError("fixture: restore failed")
        super().set_search(value)

    def bind(self, device, driver):
        directory = self.path(driver)
        directory.mkdir(parents=True, exist_ok=True)
        (self.path(device) / "driver").symlink_to(directory)

    def load_module(self, name, *params):
        self.calls.append(("load", name, *params))
        assert not self.path("/usr/lib/firmware/google/rgx.fw.signed").exists()
        current = Path(self.text(prep.FW_SEARCH))
        assert current.is_relative_to(self.path(prep.RUN))
        self.firmware_seen = current / "google/rgx.fw.signed"
        assert self.firmware_seen.read_bytes() == FW
        assert self.firmware_seen.stat().st_mode & 0o777 == 0o600
        if name == "clk-lga-gpu-pf-state":
            if self.failure == "clock":
                raise subprocess.CalledProcessError(1, ("insmod", name))
            self.write(prep.module_note("clk_lga_gpu_pf_state"), NOTES["clk_lga_gpu_pf_state"])
            self.bind(prep.CLOCK, prep.CLOCK_DRIVER)
            return
        if self.failure == "power":
            raise subprocess.CalledProcessError(1, ("insmod", name))
        if self.failure == "interrupted":
            raise InterruptedError("fixture signal")
        self.bind(prep.GPU, prep.PVR_DRIVER)
        self.write(prep.module_note("powervr"), NOTES["powervr"])
        for param, (_, expected) in prep.PARAMS.items():
            self.write("/sys/module/powervr/parameters/" + param, expected.encode())
        if self.failure == "retained":
            return
        (self.path("/sys/class/drm/renderD128")).mkdir(parents=True)
        (self.path("/sys/class/drm/renderD128/device")).symlink_to(self.path(prep.GPU))
        self.write("/dev/dri/renderD128", b"")

    def sleep(self, seconds):
        pass


class Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.m = Mock(Path(directory.name))
        for path, data in {
            "/sys/kernel/notes": b"paired kernel",
            "/usr/bin/rango-fastboot-native": b"paired helper",
            "/proc/bootconfig": b'androidboot.slot_suffix = "_b"\n',
            "/proc/cmdline": b"root=/dev/sda35",
            "/proc/1/comm": b"systemd\n",
            "/proc/sys/kernel/random/boot_id": BOOT.encode(),
            "/var/lib/omamobile/root-boot-pending": (BOOT + "\n").encode(),
            "/sys/firmware/devicetree/base/compatible": b"google,lga-rango\0google,lga\0",
            prep.FW_SEARCH: b"\n",
            "/home/local-fw": FW,
        }.items():
            self.m.write(path, data)
        self.fw = self.m.path("/home/local-fw")
        self.m.path(prep.GPU).mkdir(parents=True)
        self.m.path(prep.CLOCK).mkdir(parents=True)
        self.m.path("/run").mkdir()
        for name in prep.MODULES:
            self.m.write(prep.PROFILE / "modules" / (name + ".ko"), name.encode())
        constants = dict(
            KERNEL_NOTES=digest(b"paired kernel"), NATIVE_HELPER=digest(b"paired helper"),
            FIRMWARE_SHA=digest(FW), MODULES={name: digest(name.encode()) for name in prep.MODULES},
            STOCK_PVR_NOTE=digest(STOCK), DEPENDENCY_NOTES={k: digest(v) for k, v in DEPS.items()}, LOADED_NOTES={k: digest(v) for k, v in NOTES.items()},
        )
        self.addCleanup(patch.stopall)
        if os.geteuid() != 0:
            # Exercise ownership checks with the fixture owner's UID. The live
            # entry still compares against root and rejects nonroot callers.
            original = prep.Path.lstat
            def fakeroot(path):
                st = original(path)
                if path in (self.m.path("/var/lib/omamobile/root-boot-pending"),
                            self.m.path("/var/lib/omamobile/root-boot-ready")):
                    fields = list(st)
                    fields[4] = 0
                    return os.stat_result(fields)
                return st
            patch.object(prep.Path, "lstat", fakeroot).start()
        patch.multiple(prep, **constants).start()

    def action(self, mode="prepare"):
        return prep.run_action(self.m, mode, self.fw)

    def test_check_is_read_only(self):
        self.assertEqual(self.action("check"), "preflight passed")
        self.assertEqual(self.m.calls, [])
        self.assertFalse(self.m.exists(prep.RUN))
        self.assertFalse(self.m.exists(prep.AUTOLOAD_RULE))

    def test_success_and_repeat(self):
        self.m.write(prep.module_note("powervr"), STOCK)
        self.m.write("/sys/module/powervr/refcnt", b"0")
        self.assertEqual(self.action(), "prepared /dev/dri/renderD128")
        self.assertEqual([call[:2] for call in self.m.calls if call[0] == "load"],
                         [("load", "clk-lga-gpu-pf-state"), ("load", "powervr")])
        self.assertEqual(self.m.calls[0], ("/usr/bin/rmmod", "powervr"))
        self.assertIn("laguna_demand_khz=1094000", self.m.calls[-2])
        self.assertEqual(self.m.text(prep.FW_SEARCH), "")
        self.assertFalse(self.m.firmware_seen.exists())
        self.fw.unlink()
        count = len(self.m.calls)
        self.assertEqual(prep.run_action(self.m, "prepare"), "already prepared /dev/dri/renderD128")
        self.assertEqual(prep.run_action(self.m, "check"), "already prepared /dev/dri/renderD128")
        self.assertEqual(len(self.m.calls), count)

    def test_live_binding_disappears_after_success(self):
        self.action()
        (self.m.path(prep.GPU) / "driver").unlink()
        count = len(self.m.calls)
        with self.assertRaisesRegex(prep.Refused, "registration"):
            self.action()
        self.assertEqual(len(self.m.calls), count)

    def test_preflight_bad_firmware_keeps_attempt_available(self):
        self.fw.write_bytes(b"bad")
        with self.assertRaisesRegex(prep.Refused, "CP4A image"):
            self.action()
        self.assertEqual(self.m.calls, [])
        self.assertFalse(self.m.exists(prep.RUN / "attempted"))
        self.fw.write_bytes(FW)
        self.assertEqual(self.action(), "prepared /dev/dri/renderD128")

    def test_ready_marker_counts_as_the_guarded_boot(self):
        pending = self.m.path("/var/lib/omamobile/root-boot-pending")
        ready = self.m.path("/var/lib/omamobile/root-boot-ready")
        pending.rename(ready)
        self.assertEqual(self.action("check"), "preflight passed")
        for wrong in (b"old boot\n", (BOOT + "\n").encode() + b"x"):
            with self.subTest(wrong=wrong):
                ready.write_bytes(wrong)
                with self.assertRaisesRegex(prep.Refused, "guarded boot marker"):
                    self.action("check")
        ready.unlink()
        ready.symlink_to(pending)
        pending.write_bytes((BOOT + "\n").encode())
        pending.unlink()
        with self.assertRaisesRegex(prep.Refused, "guarded boot marker"):
            self.action("check")
        self.assertEqual(self.m.calls, [])

    def test_other_boot_or_helper_or_modem_refused_without_mutation(self):
        for path, wrong, valid in (
            ("/proc/bootconfig", b'androidboot.slot_suffix = "_a"\n', b'androidboot.slot_suffix = "_b"\n'),
            ("/sys/kernel/notes", b"another kernel", b"paired kernel"),
            ("/usr/bin/rango-fastboot-native", b"another helper", b"paired helper"),
            ("/var/lib/omamobile/root-boot-pending", b"old boot\n", (BOOT + "\n").encode()),
        ):
            with self.subTest(path=path):
                self.m.write(path, wrong)
                with self.assertRaises(prep.Refused):
                    self.action()
                self.m.write(path, valid)
        self.m.failure = "omamobile-modem.service"
        with self.assertRaisesRegex(prep.Refused, "modem"):
            self.action()
        self.assertEqual(self.m.calls, [])
        self.assertFalse(self.m.exists(prep.RUN))

    def test_busy_or_unexpected_stock_or_legacy_attempt(self):
        self.m.write(prep.module_note("powervr"), b"foreign")
        with self.assertRaisesRegex(prep.Refused, "not the known unbound"):
            self.action()
        self.m.write(prep.module_note("powervr"), STOCK)
        self.m.write("/sys/module/powervr/refcnt", b"1")
        with self.assertRaisesRegex(prep.Refused, "holders"):
            self.action()
        self.m.write("/run/rango-gpu-color/attempted", b"")
        with self.assertRaisesRegex(prep.Refused, "legacy"):
            self.action()
        self.assertEqual(self.m.calls, [])

    def test_standard_firmware_or_busy_search(self):
        self.m.write("/usr/lib/firmware/google/rgx.fw.signed.zst", b"fixture")
        with self.assertRaisesRegex(prep.Refused, "standard firmware"):
            self.action()
        self.m.path("/usr/lib/firmware/google/rgx.fw.signed.zst").unlink()
        self.m.write(prep.FW_SEARCH, b"/run/foreign")
        with self.assertRaisesRegex(prep.Refused, "search path is busy"):
            self.action()
        self.assertEqual(self.m.calls, [])

    def test_concurrent_claim_is_refused(self):
        run = self.m.path(prep.RUN)
        run.mkdir(mode=0o700)
        with (run / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(prep.Refused, "another GPU preparation"):
                self.action()
        self.assertEqual(self.m.calls, [])

    def test_async_probe_guard(self):
        for option in (b"driver_async_probe=powervr", b"driver_async_probe=*",
                       b"driver_async_probe=google-lga-gpu-pf-state"):
            self.m.write("/proc/cmdline", option)
            with self.assertRaisesRegex(prep.Refused, "GPU async probe"):
                self.action()
        self.assertEqual(self.m.calls, [])
        self.m.write("/proc/cmdline", b"driver_async_probe=*,powervr,google-lga-gpu-pf-state")
        self.assertEqual(self.action(), "prepared /dev/dri/renderD128")
        self.assertTrue(all(call[2] == "async_probe=0" for call in self.m.calls if call[0] == "load"))

    def test_already_loaded_wrong_dependency_refused(self):
        self.m.write(prep.module_note("gpu_sched"), b"foreign")
        with self.assertRaisesRegex(prep.Refused, "unexpected gpu_sched dependency"):
            self.action()
        self.assertEqual(self.m.calls, [])
        self.assertFalse(self.m.exists(prep.RUN / "attempted"))

    def test_new_dependency_failure_blocks_first_gpu_load(self):
        self.m.failure = "deps"
        with self.assertRaisesRegex(prep.Refused, "unexpected gpu_sched dependency"):
            self.action()
        self.assertEqual([call for call in self.m.calls if call[0] == "load"], [])
        self.assertEqual(self.m.text(prep.FW_SEARCH), "")
        with self.assertRaisesRegex(prep.Refused, "already attempted"):
            self.action()

    def test_clock_failure_blocks_second_attempt(self):
        self.failed("clock")

    def test_gpu_insmod_failure_blocks_second_attempt(self):
        self.failed("power")

    def test_signal_restores_firmware_path(self):
        self.failed("interrupted")

    def test_retained_binding_without_render_node_is_not_success(self):
        self.failed("retained")

    def test_search_restore_failure_blocks_second_attempt(self):
        self.failed("restore")

    def failed(self, reason):
        self.m.failure = reason
        with self.assertRaises((prep.Refused, OSError, subprocess.SubprocessError)):
            self.action()
        self.assertEqual(self.m.exists(prep.RUN / "attempted"), True)
        self.assertEqual(self.m.exists(prep.RUN / "ready"), False)
        self.assertFalse(self.m.firmware_seen.exists())
        if reason != "restore":
            self.assertEqual(self.m.text(prep.FW_SEARCH), "")
        count = len(self.m.calls)
        with self.assertRaisesRegex(prep.Refused, "already attempted"):
            self.action()
        self.assertEqual(len(self.m.calls), count)


if __name__ == "__main__":
    unittest.main(verbosity=2)
