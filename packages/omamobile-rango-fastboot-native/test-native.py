#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests. No systemctl jobs, mount changes, sync, or reboot syscalls."""

import ctypes
import errno
import json
import pathlib
import runpy
import subprocess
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
ACTIVATION_PATTERNS = ("*.socket", "*.timer", "*.path", "*.automount")
RFKILL_UNITS = ("systemd-rfkill.socket", "systemd-rfkill.service")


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
        self.armed = True
        self.swap = False
        self.survivors = False
        self.peer_active = False
        self.activation_results = []
        self.rfkill_active = ()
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

    def watchdogs_ready(self):
        if self.watchdog:
            raise Refused("watchdog active")
        return self.armed

    def disarm_runtime_watchdog(self):
        self.events.append(("disarm",))
        if self.fault == "disarm":
            raise Refused("runtime watchdog read back not 0")
        self.armed = False

    def watchdogs_idle(self):
        if self.watchdog or self.armed:
            raise Refused("watchdog active")

    def quiet_jobs(self):
        if self.fault == "jobs":
            raise Refused("pending job")

    quiet_activation = code["Machine"].quiet_activation

    def active_units(self, *units):
        if units == ACTIVATION_PATTERNS:
            if self.peer_active:
                return ["fixture.socket"]
            return self.activation_results.pop(0) if self.activation_results else []
        if units == code["DRAIN_UNITS"]:
            return ["user@1000.service", "user-runtime-dir@1000.service", "session-4.scope",
                    "systemd-journald.socket", *[unit for unit in self.rfkill_active if unit in units]]
        return [units[0]]

    def only_console_processes(self):
        if self.survivors:
            raise Refused("leftover userspace")

    def ctl(self, *arguments):
        self.events.append(arguments)
        if self.fault == "isolate" and arguments[0] == "isolate":
            raise Refused("isolation failed")

    def verify_rfkill_conditions(self):
        if self.fault == "rfkill-profile":
            raise Refused("loaded rfkill condition differs or is missing")

    def rfkill_status(self):
        return {unit: "ActiveState=inactive" for unit in RFKILL_UNITS}

    def stop_maintenance_units(self, units):
        self.ctl("stop", *units)
        return subprocess.CompletedProcess(units, 0, "Enqueued rfkill stop", "")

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
        self.assertEqual(self.m.events, [("disarm",), ("isolate", target),
                         ("stop", "user@1000.service", "user-runtime-dir@1000.service", "session-4.scope",
                          "systemd-journald.socket", *RFKILL_UNITS),
                         ("syncfs",), ("remount", "ro"), ("RESTART2", "bootloader")])

    def test_exact_rfkill_socket_and_service_are_drained_together(self):
        baseline = ("user@*.service", "user-runtime-dir@*.service", "session-*.scope", "systemd-udevd*",
                    "proc-sys-fs-binfmt_misc.automount", "systemd-journald*.socket", "systemd-journald*.service")
        self.assertEqual(code["DRAIN_UNITS"], baseline + RFKILL_UNITS)
        self.m.rfkill_active = RFKILL_UNITS
        with self.assertRaises(HandedToKernel):
            run(self.m, "request")
        self.assertEqual(self.m.events[2][-2:], RFKILL_UNITS)
        self.assertEqual(self.m.events[2][0], "stop")
        self.assertEqual(self.m.events[3:], [("syncfs",), ("remount", "ro"), ("RESTART2", "bootloader")])

    def test_inhibition_is_armed_before_isolate_and_owned_until_resume(self):
        marker = self.state.parent / code["RFKILL_MARKER"]
        invoke = self.m.ctl

        def verify_before_isolate(*args):
            if args[0] == "isolate":
                self.assertEqual(marker.read_bytes(), code["rfkill_marker_bytes"](
                    json.loads(self.state.read_bytes())))
            invoke(*args)

        self.m.ctl = verify_before_isolate
        self.m.activation_results = [["systemd-rfkill.socket"]]
        with self.assertRaises(Refused):
            run(self.m, "request")
        trace = json.loads((self.state.parent / "rfkill-drain.json").read_bytes())
        self.assertNotIn("systemd-rfkill.socket", trace["listed"])
        self.assertEqual(trace["requested"][-2:], list(RFKILL_UNITS))
        self.assertEqual(trace["returncode"], 0)
        self.assertIn("Enqueued rfkill stop", trace["stdout"])
        self.assertTrue(marker.exists())
        self.assertNotIn(("RESTART2", "bootloader"), self.m.events)
        run(self.m, "resume")
        self.assertFalse(marker.exists())
        self.assertFalse(self.state.exists())
        self.assertFalse(any(action[0] == "start" for action in self.m.events))

    def test_missing_conditions_and_foreign_marker_refuse_without_mutation(self):
        marker = self.state.parent / code["RFKILL_MARKER"]
        self.m.fault = "rfkill-profile"
        with self.assertRaisesRegex(Refused, "loaded rfkill condition"):
            run(self.m, "request")
        self.assertEqual(self.m.events, [])
        self.assertFalse(self.state.exists())
        self.m.fault = None
        marker.write_text("external owner\n")
        with self.assertRaisesRegex(Refused, "prior rfkill inhibition marker"):
            run(self.m, "request")
        self.assertEqual(marker.read_text(), "external owner\n")
        self.assertFalse(self.state.exists())

    def test_resume_restores_root_but_does_not_remove_replaced_marker(self):
        self.m.activation_results = [[], ["systemd-rfkill.socket"]]
        with self.assertRaises(Refused):
            run(self.m, "request")
        marker = self.state.parent / code["RFKILL_MARKER"]
        marker.write_text("external owner\n")
        with self.assertRaisesRegex(Refused, "does not belong"):
            run(self.m, "resume")
        self.assertEqual(self.m.mode, "rw")
        self.assertTrue(self.state.exists())
        self.assertEqual(marker.read_text(), "external owner\n")

    def test_loaded_rfkill_condition_requires_exact_negation_without_trigger(self):
        expected = [["ConditionPathExists", False, True, "/etc/initrd-release", 0],
                    ["ConditionPathExists", False, True, "/run/rango-fastboot-native/rfkill-inhibit", 0]]
        code["verify_loaded_conditions"]({"type": "a(sbbsi)", "data": expected})
        for modified in (expected[:1], [expected[0], ["ConditionPathExists", True, True, expected[1][3], 0]],
                         [expected[0], ["ConditionPathExists", False, False, expected[1][3], 0]]):
            with self.assertRaisesRegex(Refused, "loaded rfkill condition differs"):
                code["verify_loaded_conditions"]({"type": "a(sbbsi)", "data": modified})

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

    def test_disarm_is_the_last_check_before_the_first_change(self):
        for armed in (True, False):
            with self.subTest(armed=armed):
                m = Fixture()
                m.armed = armed
                order = []
                for name in ("idle_modem", "watchdogs_ready", "quiet_jobs", "verify_rfkill_conditions"):
                    method = getattr(m, name)
                    setattr(m, name, lambda method=method, name=name: (order.append(name), method())[1])
                with self.assertRaises(HandedToKernel):
                    run(m, "request")
                self.assertEqual(order[:4], ["idle_modem", "watchdogs_ready", "quiet_jobs", "verify_rfkill_conditions"])
                self.assertEqual(m.events[:2], [("disarm",), ("isolate", target)])
                self.assertEqual(m.events.count(("disarm",)), 1)
                run(m, "resume")

    def test_refused_disarm_changes_nothing_else(self):
        self.m.fault = "disarm"
        with self.assertRaisesRegex(Refused, "read back"):
            run(self.m, "request")
        self.assertEqual(self.m.events, [("disarm",)])
        self.assertFalse(self.state.exists())
        self.assertFalse((self.state.parent / code["RFKILL_MARKER"]).exists())

    def test_prepare_neither_disarms_nor_requires_it(self):
        run(self.m, "prepare")
        self.assertNotIn(("disarm",), self.m.events)
        self.m.watchdog = True
        with self.assertRaises(Refused):
            run(self.m, "prepare")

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

    def test_activation_guard_refuses_in_both_phases(self):
        cases = (
            ("after drain", "rw", [["systemd-journald-dev-log.socket"]]),
            ("after root read-only verification", "ro", [[], ["systemd-udevd-kernel.socket"]]),
        )
        for phase, mode, scans in cases:
            with self.subTest(phase=phase):
                m = Fixture()
                m.activation_results = scans.copy()
                m.restart2 = Mock()
                with self.assertRaisesRegex(Refused, f"^{phase}: activation units still active") as error:
                    run(m, "request")
                self.assertIn(scans[-1][0], str(error.exception))
                m.restart2.assert_not_called()
                self.assertEqual(m.mode, mode)
                self.assertTrue(self.state.exists())
                run(m, "resume")
                self.assertEqual(m.mode, "rw")
                self.assertFalse(self.state.exists())

    def test_activation_diagnostic_bounds_long_names_and_retains_query(self):
        machine = code["Machine"]()
        names = ["a" * 248 + ".socket", "b" * 249 + ".timer", "fixture.path", "fixture.automount"]
        phases = ("active", "activating", "reloading", "deactivating")
        machine.ctl = Mock(return_value="\n".join(f"{name} loaded {state} waiting fixture"
                                                   for name, state in zip(names, phases)))
        with self.assertRaisesRegex(Refused, "^after root read-only verification:") as error:
            machine.quiet_activation("after root read-only verification")
        diagnostic = f"rango-fastboot-native: {error.exception}"
        self.assertIn("activation units still active (4)", diagnostic)
        self.assertIn("a" * 61 + "..., " + "b" * 61 + "... (+2 more)", diagnostic)
        self.assertLessEqual(len(diagnostic), 240)
        machine.ctl.assert_called_once_with("list-units", "--plain", "--no-legend",
                                            "--state=active,activating,deactivating,reloading",
                                            *ACTIVATION_PATTERNS)

    def test_rfkill_socket_still_or_again_active_refuses_before_restart2(self):
        cases = (
            ("after drain", "rw", [[RFKILL_UNITS[0]]]),
            ("after root read-only verification", "ro", [[], [RFKILL_UNITS[0]]]),
        )
        for phase, mode, scans in cases:
            with self.subTest(phase=phase):
                m = Fixture()
                m.rfkill_active = RFKILL_UNITS
                m.activation_results = scans.copy()
                m.restart2 = Mock()
                with self.assertRaises(Refused) as error:
                    run(m, "request")
                self.assertEqual(str(error.exception), f"{phase}: activation units still active (1): {RFKILL_UNITS[0]}")
                self.assertEqual(m.events[2][-2:], RFKILL_UNITS)
                self.assertEqual(m.mode, mode)
                m.restart2.assert_not_called()
                self.assertTrue(self.state.exists())
                run(m, "resume")
                self.assertEqual(m.mode, "rw")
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


    def watchdog_machine(self, runtime="t 30000000", states=("inactive", "active"), device='s "/dev/watchdog1"'):
        root = self.state.parent / "watchdogs"
        m = code["Machine"]()
        props = {"WatchdogDevice": device, "RuntimeWatchdogUSec": runtime, "RebootWatchdogUSec": "t 120000000"}
        writes = []
        m.manager_property = props.__getitem__

        def set_off():
            writes.append("RuntimeWatchdogUSec=0")
            props["RuntimeWatchdogUSec"] = m.readback
            (root / "watchdog1/state").write_text(m.state_after + "\n")

        m.readback, m.state_after = "t 0", "inactive"
        m.set_runtime_watchdog_off = set_off
        m.ctl = Mock(side_effect=lambda *a: "0" if props["RuntimeWatchdogUSec"] == "t 0" else "30s")
        m.text = {"/proc/cmdline": "rdinit=/init", "/sys/module/watchdog/parameters/handle_boot_enabled": "Y\n",
                  "/sys/module/watchdog/parameters/open_timeout": "0\n"}.__getitem__
        for index, (address, state) in enumerate(zip(("200c4000", "200c5000"), states)):
            dev = root / f"watchdog{index}"
            node = self.state.parent / f"watchdog@{address}"
            node.mkdir(exist_ok=True)
            (dev / "device").mkdir(parents=True, exist_ok=True)
            if not (dev / "device/of_node").is_symlink():
                (dev / "device/of_node").symlink_to(node)
            (dev / "state").write_text(state + "\n")
        return m, root, props, writes

    def test_ready_accepts_off_or_armed_30_s_only(self):
        for runtime, states, armed in (("t 0", ("inactive", "inactive"), False),
                                       ("t 30000000", ("inactive", "active"), True)):
            m, root, _, writes = self.watchdog_machine(runtime, states)
            self.assertIs(m.watchdogs_ready(root), armed)
            self.assertEqual(writes, [])
        for runtime, states, device in (("t 60000000", ("inactive", "active"), 's "/dev/watchdog1"'),
                                        ("t 18446744073709551615", ("inactive", "active"), 's "/dev/watchdog1"'),
                                        ("t 30000000", ("inactive", "inactive"), 's "/dev/watchdog1"'),
                                        ("t 0", ("inactive", "active"), 's "/dev/watchdog1"'),
                                        ("t 30000000", ("active", "active"), 's "/dev/watchdog1"'),
                                        ("t 0", ("active", "inactive"), 's "/dev/watchdog1"'),
                                        ("t 30000000", ("inactive", "active"), 's "/dev/watchdog0"'),
                                        ("t 30000000", ("inactive", "active"), 's ""')):
            with self.subTest(runtime=runtime, states=states, device=device):
                m, root, _, writes = self.watchdog_machine(runtime, states, device)
                with self.assertRaises(Refused):
                    m.watchdogs_ready(root)

    def test_ready_refuses_watchdog_boot_arguments_and_inventory(self):
        m, root, _, _ = self.watchdog_machine()
        for arg in ("watchdog.handle_boot_enabled=0", "watchdog.open_timeout=5", "watchdog.test_option=1",
                    "watchdog.stop_on_reboot=0"):
            with self.subTest(arg=arg):
                text = {"/proc/cmdline": "rdinit=/init " + arg,
                        "/sys/module/watchdog/parameters/handle_boot_enabled": "Y\n",
                        "/sys/module/watchdog/parameters/open_timeout": "0\n"}.__getitem__
                m.text = text
                with self.assertRaisesRegex(Refused, "kernel watchdog handling"):
                    m.watchdogs_ready(root)
                idle, idle_root, _, _ = self.watchdog_machine("t 0", ("inactive", "inactive"))
                idle.text = text
                with self.assertRaisesRegex(Refused, "kernel watchdog handling"):
                    idle.watchdogs_idle(idle_root)
        m, root, _, _ = self.watchdog_machine()
        extra = root / "watchdog2"
        (extra / "device").mkdir(parents=True)
        (extra / "device/of_node").symlink_to(self.state.parent / "watchdog@200c4000")
        (extra / "state").write_text("inactive\n")
        with self.assertRaises(Refused):
            m.watchdogs_ready(root)
        m, root, _, _ = self.watchdog_machine()
        for path in sorted((root / "watchdog1").rglob("*"), reverse=True):
            path.unlink() if not path.is_dir() or path.is_symlink() else path.rmdir()
        (root / "watchdog1").rmdir()
        with self.assertRaises(Refused):
            m.watchdogs_ready(root)

    def test_disarm_writes_once_and_ends_in_the_idle_gate(self):
        m, root, props, writes = self.watchdog_machine()
        m.disarm_runtime_watchdog(root, tries=2)
        self.assertEqual(writes, ["RuntimeWatchdogUSec=0"])
        self.assertEqual(props["RuntimeWatchdogUSec"], "t 0")
        self.assertEqual(props["RebootWatchdogUSec"], "t 120000000")
        m.watchdogs_idle(root)
        m, root, props, writes = self.watchdog_machine("t 0", ("inactive", "inactive"))
        m.disarm_runtime_watchdog(root, tries=2)
        self.assertEqual(writes, [])

    def test_disarm_refuses_failed_write_readback_or_active_watchdog(self):
        m, root, _, writes = self.watchdog_machine()
        m.set_runtime_watchdog_off = Mock(side_effect=subprocess.CalledProcessError(1, "busctl"))
        with self.assertRaises(subprocess.CalledProcessError):
            m.disarm_runtime_watchdog(root, tries=2)
        m, root, _, writes = self.watchdog_machine()
        m.readback = "t 30000000"
        with self.assertRaisesRegex(Refused, "read back"):
            m.disarm_runtime_watchdog(root, tries=2)
        m, root, _, writes = self.watchdog_machine()
        m.state_after = "active"
        with patch.object(code["time"], "sleep") as sleep, self.assertRaisesRegex(Refused, "userspace-active"):
            m.disarm_runtime_watchdog(root, tries=3)
        self.assertEqual(sleep.call_count, 2)
        m, root, props, writes = self.watchdog_machine("t 60000000")
        with self.assertRaises(Refused):
            m.disarm_runtime_watchdog(root, tries=2)
        self.assertEqual(writes, [])

    def test_disarm_requires_the_daily_reboot_watchdog_before_any_write(self):
        for value in ("", "t 0", "t 60000000", "t ", "u 120000000", "t 120000000 "):
            with self.subTest(value=value):
                m, root, props, writes = self.watchdog_machine()
                props["RebootWatchdogUSec"] = value
                with self.assertRaisesRegex(Refused, "unexpected reboot watchdog"):
                    m.disarm_runtime_watchdog(root, tries=2)
                self.assertEqual(writes, [])

    def test_disarm_refuses_a_changed_reboot_watchdog(self):
        m, root, props, writes = self.watchdog_machine()
        set_off = m.set_runtime_watchdog_off

        def also_reboot():
            set_off()
            props["RebootWatchdogUSec"] = "t 0"

        m.set_runtime_watchdog_off = also_reboot
        with self.assertRaisesRegex(Refused, "reboot watchdog"):
            m.disarm_runtime_watchdog(root, tries=2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
