#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests. No systemctl jobs, mount changes, sync, or reboot syscalls."""

import ctypes
import errno
import pathlib
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


here = pathlib.Path(__file__).resolve().parent
code = runpy.run_path(str(here / "rango-fastboot-native"))
run = code["run"]
Refused = code["Refused"]
target = code["TARGET"]
console = code["CONSOLE"]
boot = "bc5cda8f-1021-47d3-bcda-623718c4405f"


class HandedToKernel(Exception):
    pass


class Fixture:
    def __init__(self):
        self.events = []
        self.mode = "rw"
        self.dev = "8:35"
        self.fault = None
        self.modem = False
        self.watchdog = False
        self.swap = False
        self.survivors = False
        self.peer_active = False
        self.restart_error = None
        self.console_ready = True

    def identity(self):
        if self.fault == "kernel":
            raise Refused("wrong kernel or DT")
        return boot

    def console(self):
        if not self.console_ready:
            raise Refused("no authenticated tty")

    def console_available(self):
        self.console()

    def idle_modem(self):
        if self.modem:
            raise Refused("modem state")

    def watchdogs_idle(self):
        if self.watchdog:
            raise Refused("watchdog active")

    def quiet_jobs(self):
        if self.fault == "jobs":
            raise Refused("pending job")

    def quiet_activation(self):
        if self.peer_active:
            raise Refused("pending activator")

    def active_units(self, *units):
        if units == code["DRAIN_UNITS"]:
            return ["user@1000.service", "user-runtime-dir@1000.service", "session-4.scope", "systemd-journald.socket"]
        return [units[0]]

    def only_console_processes(self):
        if self.survivors:
            raise Refused("leftover userspace")

    def ctl(self, *arguments):
        self.events.append(arguments)
        if self.fault == "isolate" and arguments[0] == "isolate":
            raise Refused("isolation failed")

    def root(self, before_drain=False):
        if self.swap or self.fault == "mounts":
            raise Refused("unexpected swap or persistent mount")
        return code["mount_table"](f"31 1 {self.dev} / / {self.mode},relatime - ext4 /dev/sda35 {self.mode}\n")[0]

    def sync_root(self):
        self.events.append(("syncfs",))
        if self.fault == "sync":
            raise OSError(errno.EIO, "sync failure")

    def remount(self, flags, read_only):
        assert flags == 1 << 21
        self.events.append(("remount", "ro" if read_only else "rw"))
        if self.fault == "remount":
            raise OSError(errno.EBUSY, "remount failure")
        if self.fault != "remount-silent":
            self.mode = "ro" if read_only else "rw"

    def restart2(self):
        assert self.mode == "ro"
        self.events.append(("RESTART2", "bootloader"))
        if self.restart_error:
            raise OSError(self.restart_error, "mocked reboot preparation failed")
        raise HandedToKernel()


class NativeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = pathlib.Path(temporary.name)
        state = patch.dict(run.__globals__, RUN=root, STATE=root / "root.json")
        state.start()
        self.addCleanup(state.stop)
        self.state = root / "root.json"
        self.m = Fixture()

    def test_prepare_only_starts_authenticated_console(self):
        run(self.m, "prepare")
        self.assertEqual(self.m.events, [("start", console)])
        self.assertFalse(self.state.exists())

    def test_positive_drain_sync_remount_then_exact_restart2(self):
        with self.assertRaises(HandedToKernel):
            run(self.m, "request")
        self.assertEqual(self.m.events, [("isolate", target),
                         ("stop", "user@1000.service", "user-runtime-dir@1000.service", "session-4.scope",
                          "systemd-journald.socket"),
                         ("syncfs",), ("remount", "ro"), ("RESTART2", "bootloader")])

    def test_early_refusals_do_not_drain_or_request(self):
        for attr, value in (("console_ready", False), ("modem", True), ("watchdog", True), ("swap", True),
                            ("fault", "kernel"), ("fault", "mounts"), ("fault", "jobs")):
            with self.subTest(attr=attr, value=value):
                m = Fixture()
                setattr(m, attr, value)
                with self.assertRaises(Refused):
                    run(m, "request")
                self.assertEqual(m.events, [])
                self.assertFalse(self.state.exists())

    def test_incomplete_isolation_and_unquiesced_userspace_do_not_reach_sync(self):
        for attr, value in (("fault", "isolate"), ("survivors", True), ("peer_active", True)):
            with self.subTest(attr=attr):
                m = Fixture()
                setattr(m, attr, value)
                with self.assertRaises(Refused):
                    run(m, "request")
                self.assertNotIn(("syncfs",), m.events)
                run(m, "resume")
                self.assertFalse(self.state.exists())

    def test_sync_and_remount_failures_no_request(self):
        for fault in ("sync", "remount", "remount-silent"):
            with self.subTest(fault=fault):
                m = Fixture()
                m.fault = fault
                with self.assertRaises((OSError, Refused)):
                    run(m, "request")
                self.assertNotIn(("RESTART2", "bootloader"), m.events)
                run(m, "resume")
                self.assertFalse(self.state.exists())

    def test_rsbm_errors_no_fallback_and_explicit_linux_resume(self):
        for error in (errno.ENODEV, errno.EBUSY, errno.EINVAL, errno.ETIMEDOUT, errno.EIO, errno.EUCLEAN):
            with self.subTest(error=error):
                m = Fixture()
                m.restart_error = error
                with self.assertRaises(OSError) as exc:
                    run(m, "request")
                self.assertEqual(exc.exception.errno, error)
                self.assertEqual(m.events[-1], ("RESTART2", "bootloader"))
                self.assertEqual(m.mode, "ro")
                with self.assertRaises(Refused):
                    run(m, "request")
                run(m, "resume")
                self.assertEqual(m.events[-1], ("remount", "rw"))
                self.assertEqual(m.events.count(("RESTART2", "bootloader")), 1)
                self.assertFalse(self.state.exists())

    def test_read_only_root_never_becomes_writable(self):
        self.m.mode = "ro"
        self.m.restart_error = errno.EIO
        with self.assertRaises(OSError):
            run(self.m, "request")
        run(self.m, "resume")
        self.assertFalse(any(event[0] == "remount" for event in self.m.events))

    def test_resume_rejects_replaced_root_and_retains_record_on_error(self):
        self.m.restart_error = errno.EIO
        with self.assertRaises(OSError):
            run(self.m, "request")
        self.m.dev = "8:36"
        with self.assertRaises(Refused):
            run(self.m, "resume")
        self.m.dev = "8:35"
        self.m.fault = "remount"
        with self.assertRaises(OSError):
            run(self.m, "resume")
        self.assertTrue(self.state.exists())
        self.assertEqual(self.m.mode, "ro")

    def test_system_call_abi_cannot_choose_plain_restart(self):
        m = code["Machine"]()
        for result, error in ((-1, errno.EUCLEAN), (-1, errno.EIO), (0, 0)):
            m.libc = Mock()
            m.libc.syscall.return_value = result
            ctypes.set_errno(error)
            with self.assertRaises((OSError, Refused)):
                m.restart2()
            m.libc.syscall.assert_called_once()
            self.assertEqual([x.value for x in m.libc.syscall.call_args.args],
                             [142, 0xFEE1DEAD, 672274793, 0xA1B2C3D4, b"bootloader"])

    def test_only_known_ephemeral_portals_allowed_before_drain(self):
        portal, volume, stacked = code["mount_table"](
            "1 0 0:44 / /run/user/1000/doc rw - fuse.portal portal rw\n"
            "2 0 8:36 / /data ro - ext4 /dev/sda36 ro\n"
            "3 0 0:45 / /mnt rw - overlay overlay rw\n"
        )
        check = code["Machine"].volatile_mount
        self.assertTrue(check(portal, True))
        for mount in (portal, volume, stacked):
            self.assertFalse(check(mount, False))
        self.assertFalse(check(volume, True))
        self.assertFalse(check(stacked, True))

    def test_watchdog_inventory_only_accepts_kernel_handling_with_no_userspace_owner(self):
        root = self.state.parent / "watchdogs"
        m = code["Machine"]()
        m.ctl = Mock(return_value="0")
        contents = {"/proc/cmdline": "rdinit=/init", "/sys/module/watchdog/parameters/handle_boot_enabled": "Y\n",
                    "/sys/module/watchdog/parameters/open_timeout": "0\n"}
        m.text = contents.__getitem__
        for index, address in enumerate(("200c4000", "200c5000")):
            dev = root / f"watchdog{index}"
            node = self.state.parent / f"watchdog@{address}"
            node.mkdir()
            (dev / "device").mkdir(parents=True)
            (dev / "device/of_node").symlink_to(node)
            (dev / "state").write_text("inactive\n")
        m.watchdogs_idle(root)
        state = root / "watchdog0/state"
        state.write_text("active\n")
        with self.assertRaises(Refused):
            m.watchdogs_idle(root)
        state.write_text("inactive\n")
        contents["/proc/cmdline"] += " watchdog.open_timeout=5"
        with self.assertRaises(Refused):
            m.watchdogs_idle(root)
        contents["/proc/cmdline"] = "rdinit=/init"
        with self.assertRaises(Refused):
            m.watchdogs_idle(self.state.parent / "absent")
        contents["/sys/module/watchdog/parameters/open_timeout"] = "5\n"
        with self.assertRaises(Refused):
            m.watchdogs_idle(root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
