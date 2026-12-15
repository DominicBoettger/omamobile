#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for rango-boot-ready and the Rango build of omamobile-bootctl.

omamobile-bootctl is compiled for the host with the Rango define and runs on
image files; nothing here touches a block device.
"""

import os
from pathlib import Path
import random
import runpy
import signal
import shutil
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
code = runpy.run_path(str(here / "rango-boot-ready"))
helper = runpy.run_path(str(here / "rango-fastboot-native"))
boot = "bc5cda8f-1021-47d3-bcda-623718c4405f"
# The d120 DSI kernel and its boot image, paired by 0.1.1-12 and refused now.
DSI_NOTES = bytes.fromhex((here / "kernel.notes.hex").read_text())
DSI_IMAGE = "1d3422413b6dc0ef81e20738ece936c917c861a263dff536f33d7a7af97bc90c"
# K1 and its boot image, paired by 0.1.1-14 and -15 and refused now.
K1_NOTES = bytes.fromhex((here / "kernel-laguna-k1-1.notes.hex").read_text())
K1_IMAGE = "12ffa285f9bcedf16362532837e103f7aa5deb45d2266ede62e62f6f5bf3fb3a"
# K2 and its boot image, paired by 0.1.1-15 and -16 and refused now.
K2_NOTES = bytes.fromhex((here / "kernel-laguna-k2-1.notes.hex").read_text())
K2_IMAGE = "9c552b018ba2c9fe2bc3c926a00ddb7e3745ac01338a7352bc82d04142f51ea6"
# K2.1 and its boot image, paired by 0.1.1-16 to -18 and refused now.
K21_NOTES = bytes.fromhex((here / "kernel-laguna-k2-2.notes.hex").read_text())
K21_IMAGE = "3cf40b1e129f76e6ba19e111897e019f57daebb88167fa9c06543906c0281b87"
K22_OLD_NOTES = bytes.fromhex((here / "kernel-laguna-k2-3.notes.hex").read_text())
K22_OLD_IMAGE = "c455b84900ee3920fdc689901e624cb37e3a86ae63fefcee77a7b0fcb5e65c66"
# K2.2 and its boot image, paired by 0.1.1-18 and -19 and refused now.
K22_NOTES = bytes.fromhex((here / "kernel-laguna-k2-3-2.notes.hex").read_text())
K22_IMAGE = "e3c52458d2e6f7bf55ff9c2466ede32dc384290e18f504b1407ae2559138078c"
# K2.4 and its boot image, paired by 0.1.1-20 only and refused now.
K24_NOTES = bytes.fromhex((here / "kernel-laguna-k2-5-3.notes.hex").read_text())
K24_IMAGE = "854690a42556a02c340691f4da26a14f66ee2fc1f7cd34c088b697b0f44866d2"
# K2.3 and its boot image, paired by 0.1.1-19 to -21 and refused now.
K23_NOTES = bytes.fromhex((here / "kernel-laguna-k2-4.notes.hex").read_text())
K23_IMAGE = "2a87efde4be2d6d5cc1176a89fb144bbdc845a6b776a8f6adfb0b6d860f4c4c4"
# The d120 kernel and its boot image, paired by 0.1.1-13 and -14 and refused now.
D120_NOTES = bytes.fromhex((here / "kernel-d120-wdt-aoc.notes.hex").read_text())
D120_IMAGE = "4c490743241fd2a82c2a0f6bb769a50fe04808ffb1b8941971307401f9835016"
DEFINE = "-DOMAMOBILE_DEVINFO_EXTRA_MINOR=19"
_build = tempfile.TemporaryDirectory()
BOOTCTL = Path(_build.name) / "omamobile-bootctl"
subprocess.run(["cc", "-O2", "-Wall", "-Werror", DEFINE, "-o", str(BOOTCTL),
                str(here / "src/omamobile-bootctl.c")], check=True)


def devinfo_image(major=3, minor=19, a=(3, 0x00), b=(3, 0x0c), magic=b"DEVI", seed=1):
    data = bytearray(random.Random(seed).randbytes(8192))
    data[0:4] = magic
    data[4:8] = bytes([major, 0, minor, 0])
    data[0x30:0x34] = bytes([a[0], a[1], 0, 0])
    data[0x34:0x38] = bytes([b[0], b[1], 0, 0])
    return bytes(data)


class Fixture:
    """A Rango with devinfo on sdd1, boot_b on sda21 and the root on sda35."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.devinfo = tmp / "devinfo.img"
        self.devinfo.write_bytes(devinfo_image())
        self.values = {
            "/sys/firmware/devicetree/base/compatible": code["COMPATIBLE"],
            "/proc/bootconfig": b'androidboot.slot_suffix = "_b"\nandroidboot.hardware = rango\n',
            "/proc/sys/kernel/random/boot_id": (boot + "\n").encode(),
            "/sys/kernel/notes": code["PAIRED_BUILDS"][0][0],
        }
        self.parts = {"/sys/block/sda/sda21": "boot_b", "/sys/block/sda/sda35": "userdata",
                      "/sys/block/sdd/sdd1": "devinfo"}
        self.ro = {"sda": "0", "sda21": "0", "sda35": "0", "sdd": "1", "sdd1": "1"}
        self.boot_b = code["PAIRED_BUILDS"][0][1]
        self.uid = 0
        self.usb = "3: usb0    inet 172.16.42.1/24 brd 172.16.42.255 scope global usb0\n"
        self.sshd = 0
        self.calls = []
        self.fail_setrw = False
        self.slept = 0
        self.root_source = "/dev/sda35"
        self.held_during_write = None

    def euid(self):
        return 0

    def read_bytes(self, path):
        path = str(path)
        if path in self.values:
            return self.values[path]
        if path == "/dev/sdd1":
            return self.devinfo.read_bytes()
        if path.endswith("/ro"):
            return (self.ro[Path(path).parent.name] + "\n").encode()
        if path.endswith("/uevent"):
            return f"MAJOR=8\nPARTNAME={self.parts[str(Path(path).parent)]}\n".encode()
        return Path(path).read_bytes()

    def read_text(self, path):
        return self.read_bytes(path).decode()

    def lstat(self, path):
        try:
            metadata = os.lstat(path)
        except FileNotFoundError:
            return None
        return SimpleNamespace(st_mode=metadata.st_mode, st_uid=self.uid)

    def partitions(self):
        return [Path(part) for part in sorted(self.parts)]

    def disk_of(self, device):
        return {"/dev/sda35": "sda"}.get(device, "")

    def run(self, *args):
        self.calls.append(args)
        if args[0] == "ip":
            return subprocess.CompletedProcess(args, 0, self.usb, "")
        if args[0] == "systemctl":
            return subprocess.CompletedProcess(args, self.sshd, "", "")
        if args[0] == "findmnt":
            return subprocess.CompletedProcess(args, 0, self.root_source + "\n", "")
        if args[0] == "blockdev":
            name = Path(args[2]).name
            if args[1] == "--setrw" and self.fail_setrw:
                return subprocess.CompletedProcess(args, 1, "", "permission denied")
            self.ro[name] = "0" if args[1] == "--setrw" else "1"
            return subprocess.CompletedProcess(args, 0, "", "")
        assert args[0] == code["BOOTCTL"] and args[2] == "/dev/sdd1", args
        if "--i-understand" in args:
            self.held_during_write = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        if "--i-understand" in args and "1" in (self.ro["sdd"], self.ro["sdd1"]):
            return subprocess.CompletedProcess(args, 1, "", "open for writing: Read-only file system")
        result = subprocess.run([str(BOOTCTL), args[1], str(self.devinfo), *args[3:]],
                                capture_output=True, text=True, check=False)
        return subprocess.CompletedProcess(args, result.returncode,
                                           result.stdout.replace(str(self.devinfo), "/dev/sdd1"),
                                           result.stderr)

    def sleep(self, seconds):
        self.slept += seconds

    def sha256(self, path):
        assert path == "/dev/sda21", path
        return self.boot_b

    rename = staticmethod(os.rename)
    unlink = staticmethod(os.unlink)

    def fsync_dir(self, path):
        assert Path(path).is_dir()

    def save_backup(self, path, data):
        code["Machine"].save_backup(self, path, data)


class BootReadyTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.tmpdir.name)
        state = self.tmp / "state"
        state.mkdir()
        paths = {"STATE": state, "PENDING": state / "root-boot-pending",
                 "READY": state / "root-boot-ready", "BACKUPS": state / "devinfo-backups"}
        globals_ = code["main"].__globals__
        self.patcher = patch.dict(globals_, paths)
        self.patcher.start()
        self.pending, self.ready, self.backups = paths["PENDING"], paths["READY"], paths["BACKUPS"]
        self.pending.write_text(boot + "\n")
        self.machine = Fixture(self.tmp)
        self.original = self.machine.devinfo.read_bytes()

    def tearDown(self):
        self.patcher.stop()
        self.tmpdir.cleanup()

    def main(self, *argv):
        with patch("sys.stdout"), patch("sys.stderr"):
            return code["main"](list(argv), self.machine)

    def blockdev_calls(self):
        return [call[1:] for call in self.machine.calls if call[0] == "blockdev"]

    def assert_untouched(self, pending=True):
        self.assertEqual(self.machine.devinfo.read_bytes(), self.original)
        self.assertEqual(self.pending.exists(), pending)
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.blockdev_calls(), [])
        self.assertEqual((self.machine.ro["sdd"], self.machine.ro["sdd1"]), ("1", "1"))

    def test_good_boot_confirms_marker_and_marks_only_slot_b(self):
        self.assertEqual(self.main(), 0)
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.ready.read_text(), boot + "\n")
        after = self.machine.devinfo.read_bytes()
        self.assertEqual([i for i in range(len(after)) if after[i] != self.original[i]], [0x35])
        self.assertEqual(after[0x35], 0x0e)
        backups = list(self.backups.iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), self.original)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o600)
        self.assertEqual(self.blockdev_calls(), [("--setrw", "/dev/sdd"), ("--setrw", "/dev/sdd1"),
                                                 ("--setro", "/dev/sdd1"), ("--setro", "/dev/sdd")])
        self.assertEqual((self.machine.ro["sdd"], self.machine.ro["sdd1"]), ("1", "1"))
        # The unit's stop signals were held while devinfo was writable, and
        # are delivered again afterwards.
        self.assertTrue({signal.SIGTERM, signal.SIGINT, signal.SIGHUP} <= self.machine.held_during_write)
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, []))

    def test_the_k258_pair_marks_slot_b_too(self):
        self.machine.values["/sys/kernel/notes"] = code["PAIRED_BUILDS"][1][0]
        self.machine.boot_b = code["PAIRED_BUILDS"][1][1]
        self.assertEqual(self.main(), 0)
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.ready.read_text(), boot + "\n")
        after = self.machine.devinfo.read_bytes()
        self.assertEqual([i for i in range(len(after)) if after[i] != self.original[i]], [0x35])
        self.assertEqual(after[0x35], 0x0e)

    def test_second_run_in_the_same_boot_writes_nothing(self):
        self.assertEqual(self.main(), 0)
        marked = self.machine.devinfo.read_bytes()
        self.machine.calls.clear()
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.machine.devinfo.read_bytes(), marked)
        self.assertEqual(self.blockdev_calls(), [])
        self.assertEqual(self.ready.read_text(), boot + "\n")

    def test_next_boot_replaces_the_stale_ready_marker(self):
        self.ready.write_text("0d2e22f9-51ec-4863-86e2-7665ff32862b\n")
        self.assertEqual(self.main(), 0)
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.ready.read_text(), boot + "\n")

    def test_check_plans_without_writing(self):
        with patch("sys.stdout") as out, patch("sys.stderr"):
            self.assertEqual(code["main"](["--check"], self.machine), 0)
        printed = "".join(call.args[0] for call in out.write.call_args_list)
        self.assertIn("0x35: 0c -> 0e", printed)
        self.assertIn("would back up /dev/sdd1", printed)
        self.assert_untouched()

    def test_refusals_change_nothing(self):
        cases = {
            "board": lambda m: m.values.update({"/sys/firmware/devicetree/base/compatible": b"google,lga\0"}),
            "slot a": lambda m: m.values.update({"/proc/bootconfig": b'androidboot.slot_suffix = "_a"\n'}),
            "two slots": lambda m: m.values.update(
                {"/proc/bootconfig": b'androidboot.slot_suffix = "_b"\nandroidboot.slot_suffix = "_b"\n'}),
            "no usb address": lambda m: setattr(m, "usb", ""),
            "no sshd": lambda m: setattr(m, "sshd", 3),
            "foreign marker": lambda m: setattr(m, "uid", 1000),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.machine = Fixture(self.tmp)
                change(self.machine)
                self.assertEqual(self.main(), 1)
                self.assert_untouched()

    def test_usb_ssh_is_awaited_for_a_minute(self):
        self.machine.usb = ""
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.machine.slept, code["WAIT_SECONDS"])
        self.assert_untouched()

    def test_marker_states_that_are_refused_before_any_write(self):
        for name, setup in {
            "stale pending": lambda: self.pending.write_text("prior boot\n"),
            "absent pending": lambda: self.pending.unlink(),
            "pending symlink": lambda: (self.pending.unlink(), self.pending.symlink_to(self.tmp / "x")),
            "pending directory": lambda: (self.pending.unlink(), self.pending.mkdir()),
            "ready directory": lambda: self.ready.mkdir(),
        }.items():
            with self.subTest(name):
                for path in (self.pending, self.ready):
                    if path.is_dir() and not path.is_symlink():
                        path.rmdir()
                    elif path.exists() or path.is_symlink():
                        path.unlink()
                self.pending.write_text(boot + "\n")
                setup()
                before = sorted(p.name for p in self.pending.parent.iterdir())
                self.assertEqual(self.main(), 1)
                self.assertEqual(sorted(p.name for p in self.pending.parent.iterdir()), before)
                self.assertEqual(self.machine.devinfo.read_bytes(), self.original)

    def test_unpaired_kernel_or_image_keeps_the_pending_marker_and_fails(self):
        for name, change in {
            "notes": lambda m: m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][0][0][:-1] + b"\0"}),
            "boot_b": lambda m: setattr(m, "boot_b", "0" * 64),
            # the d120 DSI pair that 0.1.1-12 accepted as well, whole or mixed
            "old pair": lambda m: (m.values.update({"/sys/kernel/notes": DSI_NOTES}), setattr(m, "boot_b", DSI_IMAGE)),
            "old kernel, paired image": lambda m: m.values.update({"/sys/kernel/notes": DSI_NOTES}),
            "paired kernel, old image": lambda m: setattr(m, "boot_b", DSI_IMAGE),
            # the d120 pair that 0.1.1-13 and -14 accepted, whole or mixed
            "d120 pair": lambda m: (m.values.update({"/sys/kernel/notes": D120_NOTES}), setattr(m, "boot_b", D120_IMAGE)),
            "d120 kernel, K1 image": lambda m: m.values.update({"/sys/kernel/notes": D120_NOTES}),
            "K1 kernel, d120 image": lambda m: setattr(m, "boot_b", D120_IMAGE),
            # the K1 pair that 0.1.1-14 and -15 accepted, whole or mixed
            "K1 pair": lambda m: (m.values.update({"/sys/kernel/notes": K1_NOTES}), setattr(m, "boot_b", K1_IMAGE)),
            "K1 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K1_NOTES}),
            "K2.5 kernel, K1 image": lambda m: setattr(m, "boot_b", K1_IMAGE),
            # the K2 pair that 0.1.1-15 and -16 accepted, whole or mixed
            "K2 pair": lambda m: (m.values.update({"/sys/kernel/notes": K2_NOTES}), setattr(m, "boot_b", K2_IMAGE)),
            "K2 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K2_NOTES}),
            "K2.5 kernel, K2 image": lambda m: setattr(m, "boot_b", K2_IMAGE),
            # the K2.1 pair that 0.1.1-16 to -18 accepted, whole or mixed
            "K2.1 pair": lambda m: (m.values.update({"/sys/kernel/notes": K21_NOTES}), setattr(m, "boot_b", K21_IMAGE)),
            "K2.1 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K21_NOTES}),
            "K2.5 kernel, K2.1 image": lambda m: setattr(m, "boot_b", K21_IMAGE),
            "K2.5-8 kernel, K2.1 image": lambda m: (m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}), setattr(m, "boot_b", K21_IMAGE)),
            # the K2.2 pair that 0.1.1-18 and -19 accepted, whole or mixed
            "K2.2 pair": lambda m: (m.values.update({"/sys/kernel/notes": K22_NOTES}), setattr(m, "boot_b", K22_IMAGE)),
            "K2.2 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K22_NOTES}),
            "K2.5 kernel, K2.2 image": lambda m: setattr(m, "boot_b", K22_IMAGE),
            "K2.5-8 kernel, K2.2 image": lambda m: (m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}), setattr(m, "boot_b", K22_IMAGE)),
            # the K2.4 pair that 0.1.1-20 accepted, whole or mixed
            "K2.4 pair": lambda m: (m.values.update({"/sys/kernel/notes": K24_NOTES}), setattr(m, "boot_b", K24_IMAGE)),
            "K2.4 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K24_NOTES}),
            "K2.5 kernel, K2.4 image": lambda m: setattr(m, "boot_b", K24_IMAGE),
            "K2.5-8 kernel, K2.4 image": lambda m: (m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}), setattr(m, "boot_b", K24_IMAGE)),
            # the K2.3 pair that 0.1.1-19 to -21 accepted, whole or mixed
            "K2.3 pair": lambda m: (m.values.update({"/sys/kernel/notes": K23_NOTES}), setattr(m, "boot_b", K23_IMAGE)),
            "K2.3 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K23_NOTES}),
            "K2.5 kernel, K2.3 image": lambda m: setattr(m, "boot_b", K23_IMAGE),
            "K2.5-8 kernel, K2.3 image": lambda m: (m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}), setattr(m, "boot_b", K23_IMAGE)),
            # the superseded K2.2 pair that 0.1.1-17 accepted, whole or mixed
            "K2.2-1 pair": lambda m: (m.values.update({"/sys/kernel/notes": K22_OLD_NOTES}), setattr(m, "boot_b", K22_OLD_IMAGE)),
            "K2.2-1 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": K22_OLD_NOTES}),
            "K2.5 kernel, K2.2-1 image": lambda m: setattr(m, "boot_b", K22_OLD_IMAGE),
            "K2.5-8 kernel, K2.2-1 image": lambda m: (m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}), setattr(m, "boot_b", K22_OLD_IMAGE)),
            # each paired kernel only with its own boot image
            "K2.5 kernel, K2.5-8 image": lambda m: setattr(m, "boot_b", code["PAIRED_BUILDS"][1][1]),
            "K2.5-8 kernel, K2.5 image": lambda m: m.values.update({"/sys/kernel/notes": code["PAIRED_BUILDS"][1][0]}),
        }.items():
            with self.subTest(name):
                self.ready.unlink(missing_ok=True)
                self.pending.write_text(boot + "\n")
                self.machine = Fixture(self.tmp)
                change(self.machine)
                with patch("sys.stdout"), patch("sys.stderr") as err:
                    self.assertEqual(code["main"]([], self.machine), 1)
                printed = "".join(call.args[0] for call in err.write.call_args_list)
                self.assertIn("slot B not marked", printed)
                self.assertEqual(self.pending.read_text(), boot + "\n")
                self.assertFalse(self.ready.exists())
                self.assertEqual(self.machine.devinfo.read_bytes(), self.original)
                self.assertEqual(self.blockdev_calls(), [])
                self.assertFalse(self.backups.exists())

    def test_unsafe_devinfo_states_are_refused_before_any_write(self):
        cases = {
            "on the root disk": lambda m: m.parts.update({"/sys/block/sda/sda20": "devinfo"}) or
            m.parts.pop("/sys/block/sdd/sdd1"),
            "two devinfo": lambda m: m.parts.update({"/sys/block/sdc/sdc1": "devinfo"}),
            "disk writable": lambda m: m.ro.update({"sdd": "0"}),
            "partition writable": lambda m: m.ro.update({"sdd1": "0"}),
            "layout 3.15": lambda m: m.devinfo.write_bytes(devinfo_image(minor=15)),
            "layout 3.20": lambda m: m.devinfo.write_bytes(devinfo_image(minor=20)),
            "slot b inactive": lambda m: m.devinfo.write_bytes(devinfo_image(b=(3, 0x08))),
            "slot b unbootable": lambda m: m.devinfo.write_bytes(devinfo_image(b=(0, 0x0d))),
            "root by uuid": lambda m: setattr(m, "root_source", "UUID=0123"),
            "root on a mapper": lambda m: setattr(m, "root_source", "/dev/mapper/root"),
            "root disk unknown": lambda m: setattr(m, "root_source", "/dev/sdz9"),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.ready.unlink(missing_ok=True)
                self.pending.write_text(boot + "\n")
                self.machine = Fixture(self.tmp)
                change(self.machine)
                before = self.machine.devinfo.read_bytes()
                self.assertEqual(self.main(), 1)
                self.assertEqual(self.machine.devinfo.read_bytes(), before)
                self.assertEqual(self.blockdev_calls(), [])
                self.assertFalse(self.backups.exists())
                self.assertEqual(self.pending.read_text(), boot + "\n")
                self.assertFalse(self.ready.exists())

    def test_failed_unlock_relocks_and_writes_nothing(self):
        self.machine.fail_setrw = True
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.machine.devinfo.read_bytes(), self.original)
        self.assertEqual(self.blockdev_calls(), [("--setrw", "/dev/sdd"), ("--setro", "/dev/sdd1"),
                                                 ("--setro", "/dev/sdd")])
        self.assertEqual((self.machine.ro["sdd"], self.machine.ro["sdd1"]), ("1", "1"))
        self.assertEqual(len(list(self.backups.iterdir())), 1)
        self.assertEqual(self.pending.read_text(), boot + "\n")
        self.assertFalse(self.ready.exists())
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, []))

    def test_already_successful_slot_b_is_left_alone(self):
        self.machine.devinfo.write_bytes(devinfo_image(b=(3, 0x0e)))
        self.original = self.machine.devinfo.read_bytes()
        # Even under another kernel: a marked slot needs no pairing.
        self.machine.values["/sys/kernel/notes"] = b"other"
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.machine.devinfo.read_bytes(), self.original)
        self.assertEqual(self.blockdev_calls(), [])
        self.assertEqual(self.ready.read_text(), boot + "\n")

    def test_usage(self):
        self.assertEqual(self.main("--force"), 2)
        self.assert_untouched()


class PinTests(unittest.TestCase):
    def test_pins_match_the_helper_and_the_kernel_record(self):
        k25_notes = bytes.fromhex((here / "kernel-laguna-k2-5-6.notes.hex").read_text())
        k258_notes = bytes.fromhex((here / "kernel-laguna-k2-5-8.notes.hex").read_text())
        self.assertEqual(code["PAIRED_BUILDS"], (
            (k25_notes, "2c166eb6e9f02cb37b29a5bb7c9bbad210ae7a9e8e2238a00902e90e827b4a22"),
            (k258_notes, "4465118418ce82991993b24554305fd713b930291d1fe8519d474b2acf8ad25e")))
        self.assertEqual(helper["PAIRED_NOTES"], tuple(paired for paired, _ in code["PAIRED_BUILDS"]))
        self.assertEqual(helper["BOOT_MARKERS"], (str(code["PENDING"]), str(code["READY"])))

    def test_bootctl_is_the_reviewed_copy(self):
        ours = (here / "src/omamobile-bootctl.c").read_bytes()
        for device in ("cheetah", "lynx"):
            reference = here.parent / f"omamobile-device-{device}/src/omamobile-bootctl.c"
            self.assertEqual(ours, reference.read_bytes(), device)


class BootctlLayoutTests(unittest.TestCase):
    """Every slot B flag byte, both slot A states, seven layouts, dry and confirmed."""

    def test_rango_build_writes_only_slot_b_success_on_known_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "devinfo"
            cases = 0
            for major, minor in ((3, 3), (3, 11), (3, 14), (3, 15), (3, 19), (3, 20), (4, 19)):
                for magic in (b"DEVI", b"DEVJ"):
                    if magic != b"DEVI" and (major, minor) != (3, 19):
                        continue
                    for a_flags in (0x00, 0x04):
                        for b_flags in range(256):
                            original = devinfo_image(major, minor, (3, a_flags), (3, b_flags), magic, seed=b_flags)
                            for confirmed in (False, True):
                                image.write_bytes(original)
                                args = [str(BOOTCTL), "mark-successful", str(image), "b"]
                                if confirmed:
                                    args.append("--i-understand")
                                rc = subprocess.run(args, capture_output=True, check=False).returncode
                                after = image.read_bytes()
                                cases += 1
                                allowed = magic == b"DEVI" and (major, minor) in ((3, 15), (3, 19))
                                with self.subTest(v=f"{major}.{minor}", magic=magic, a=a_flags, b=b_flags,
                                                  confirmed=confirmed):
                                    if not allowed:
                                        self.assertEqual((rc, after), (1, original))
                                    elif b_flags & 0x02:
                                        self.assertEqual((rc, after), (0, original))
                                    elif not confirmed:
                                        self.assertEqual((rc, after), (1, original))
                                    else:
                                        expected = bytearray(original)
                                        expected[0x35] = b_flags | 0x02
                                        self.assertEqual((rc, after), (0, bytes(expected)))
            self.assertEqual(cases, 7 * 2 * 256 * 2 + 2 * 256 * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
