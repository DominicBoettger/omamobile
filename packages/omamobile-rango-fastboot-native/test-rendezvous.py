#!/usr/bin/python3
# SPDX-License-Identifier: MIT

from contextlib import contextmanager, redirect_stdout
import hashlib
import errno
import importlib.util
import io
import os
from pathlib import Path
import pty
import runpy
import select
import subprocess
import tempfile
import threading
import tty
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rendezvous", HERE / "rango-acm-rendezvous.py")
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)
BOOT = "12345678-9abc-4def-8123-456789abcdef"
INV = "a" * 32
NEXT = "b" * 32
NATIVE_FIXTURE = Path(os.environ.get("RANGO_ACM_NATIVE_FIXTURE", HERE / "rango-fastboot-native"))


class Rendezvous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keydir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.keydir.cleanup)
        cls.keys = Path(cls.keydir.name)
        for name in ("pixel", "operator", "stranger"):
            subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", cls.keys / name],
                           check=True)
        for name, identity in (("pixel", "rango-pixel"), ("operator", "rango-operator"),
                               ("stranger", "rango-pixel")):
            key = (cls.keys / f"{name}.pub").read_text()
            (cls.keys / f"{name}.allowed").write_text(f"{identity} {key}")

    def setUp(self):
        runtime = tempfile.TemporaryDirectory()
        self.addCleanup(runtime.cleanup)
        self.store = v2.Store(Path(runtime.name))
        self.restore = self.store.path / "root.json"
        self.run_native = Mock(side_effect=self.fake_native)

    def fake_native(self, action):
        if action == "request":
            self.restore.write_bytes(v2.canonical({"boot": BOOT, "was_rw": True, "mount": [1, 2, 3]}))
            return 1, "RESTART2 bootloader: I/O error"
        self.restore.unlink()
        return 0, "Original root mode verified"

    @contextmanager
    def session(self, inv=INV, action=None, boot=BOOT, start_proof=None):
        master, slave = pty.openpty()
        tty.setraw(slave)
        self.offer = self.store.offer(boot, inv, 1, 1)
        worker_offer = self.offer
        failures = []

        def listen():
            try:
                v2.maintenance(v2.Channel(slave, slave), self.store, worker_offer, self.keys / "pixel",
                               self.keys / "operator.allowed", self.restore, self.run_native, start_proof)
            except Exception as error:
                failures.append(error)
            finally:
                os.close(slave)

        try:
            ticket = self.store.arm(worker_offer, action) if action else None
        except Exception:
            self.store.close(worker_offer)
            os.close(slave)
            os.close(master)
            raise
        worker = threading.Thread(target=listen, daemon=True)
        worker.start()
        self.worker_failures = failures
        try:
            yield v2.Channel(master, master), ticket
        finally:
            os.close(master)
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive(), "PTY listener did not exit")

    def exchange(self, channel, action, ticket=None, restore=None, operator="operator", pin="pixel",
                 boot=BOOT, return_scope=None):
        return v2.respond(channel, action, boot, self.keys / operator, self.keys / f"{pin}.allowed", ticket, restore,
                          return_scope)

    def enable_request(self):
        (self.store.path / "requests-enabled").touch()

    def armed_check(self):
        with self.session(action="check") as (channel, ticket):
            result = self.exchange(channel, "check", ticket)
            self.assertEqual(result["code"], 0)
        self.assertEqual(self.worker_failures, [])
        self.run_native.assert_not_called()
        return result

    def request_failure(self):
        self.enable_request()
        self.armed_check()
        with self.session(NEXT, "request") as (channel, ticket):
            result = self.exchange(channel, "request", ticket)
        self.assertEqual(self.worker_failures, [])
        self.assertEqual(result["code"], 1)
        self.assertEqual(result["restore"], {"predecessor": NEXT, "digest": hashlib.sha256(
            self.restore.read_bytes()).hexdigest()})
        self.run_native.assert_called_once_with("request")
        return result

    def hello(self, action, ticket=None, restore=None):
        return {"kind": "hello", "action": action, "nonce": "d" * 64, "restore": restore,
                "token": ticket["token"] if ticket else None}

    def test_signed_ssh_check_has_no_ready_and_tolerates_fragmented_noise(self):
        origin = v2.Channel.send

        def inject_noise(channel, msg):
            if msg["kind"] == "hello":
                self.assertFalse(select.select([channel.input], [], [], 0.05)[0], "unexpected READY")
                # On-device observation was a 23-byte foreign CRLF line.
                os.write(channel.output, b"x" * 21 + b"\r\n")
                data = b"\n" + v2.PREFIX + v2.canonical(msg) + b"\r\n"
                for start in range(0, len(data), 13):
                    os.write(channel.output, data[start:start + 13])
            else:
                origin(channel, msg)

        with patch.object(v2.Channel, "send", inject_noise):
            result = self.armed_check()
        self.assertEqual(result["fields"]["invocation"], INV)
        self.assertIsNotNone(result["fields"]["token"])
        self.assertIsNone(self.store.read("ticket"))

    def test_host_client_opens_exclusively_before_ssh_and_verifies_check(self):
        host, server = pty.openpty()
        tty.setraw(server)
        host_path = os.ttyname(server)
        os.close(server)
        self.addCleanup(os.close, host)
        offer = self.store.offer(BOOT, INV, 1, 1)
        errors = []
        workers = []

        def ticket(hostname, action, identity, known_hosts):
            self.assertEqual(hostname, "root@rango-fixture")
            self.assertEqual(identity, self.keys / "operator")
            self.assertIn("rango-fastboot-rendezvous ssh-ed25519", known_hosts.read_text())
            self.assertRaises(OSError, os.open, host_path, os.O_RDONLY | os.O_NOCTTY)
            armed = self.store.arm(offer, action)

            def listen():
                try:
                    v2.maintenance(v2.Channel(host, host), self.store, offer, self.keys / "pixel",
                                   self.keys / "operator.allowed", self.restore, self.run_native)
                except Exception as error:
                    errors.append(error)

            worker = threading.Thread(target=listen, daemon=True)
            workers.append(worker)
            worker.start()
            return armed

        args = SimpleNamespace(action="check", boot_id=BOOT, predecessor=None, restore_digest=None,
                               arm_via="root@rango-fixture", host_pub=self.keys / "pixel.pub",
                               operator_key=self.keys / "operator", tty=host_path)
        with patch.object(v2, "fetch_ticket", side_effect=ticket), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(v2.client(args), 0)
        workers[0].join(timeout=3)
        self.assertEqual(errors, [])
        self.assertIn('"action":"check"', output.getvalue())
        self.run_native.assert_not_called()

    def test_check_only_default_refuses_request_even_after_signed_check(self):
        self.armed_check()
        with self.assertRaisesRegex(v2.Rejected, "CHECK-only"):
            with self.session(NEXT, "request"):
                pass
        self.run_native.assert_not_called()

    def test_unarmed_signed_check_cannot_admit_request(self):
        self.enable_request()
        with self.session() as (channel, _):
            self.assertEqual(self.exchange(channel, "check")["code"], 0)
        with self.assertRaisesRegex(v2.Rejected, "fresh SSH-armed"):
            with self.session(NEXT, "request"):
                pass
        self.run_native.assert_not_called()

    def test_separate_request_and_scoped_resume_without_ssh(self):
        prior = self.request_failure()
        with self.session("c" * 32) as (channel, _):
            check = self.exchange(channel, "check")
        self.assertEqual(check["restore"], prior["restore"])
        self.assertEqual(check["last_request"]["record"], prior)
        self.assertIsNone(self.store.read("check"))
        with self.session("e" * 32) as (channel, _):
            resumed = self.exchange(channel, "resume", restore=check["restore"])
        self.assertEqual(resumed["code"], 0)
        self.assertIsNone(resumed["restore"])
        self.assertFalse(self.restore.exists())
        self.assertEqual([call.args for call in self.run_native.call_args_list], [("request",), ("resume",)])
        self.assertEqual(self.worker_failures, [])

    def test_restore_hash_change_and_wrong_scope_refuse_before_native(self):
        prior = self.request_failure()
        self.run_native.reset_mock()
        with self.session("c" * 32) as (channel, _):
            channel.send(self.hello("resume", restore={**prior["restore"], "predecessor": INV}))
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "scope differs")
        self.restore.write_bytes(self.restore.read_bytes() + b" ")
        with self.session("e" * 32) as (channel, _):
            channel.send(self.hello("resume", restore=prior["restore"]))
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "restore record changed")
        self.run_native.assert_not_called()

    def test_resume_rechecks_restore_after_signature(self):
        prior = self.request_failure()
        self.run_native.reset_mock()
        with self.session("c" * 32) as (channel, _):
            channel.send(self.hello("resume", restore=prior["restore"]))
            challenge = channel.receive(v2.deadline(3))
            self.restore.write_bytes(self.restore.read_bytes() + b" ")
            channel.send({"kind": "proof", "signature": v2.sign(v2.canonical(challenge["fields"]),
                                                                self.keys / "operator", v2.RESUME_NS)})
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "restore record changed")
        self.run_native.assert_not_called()

    def test_first_bad_proof_consumes_ticket_even_if_correct_proof_follows(self):
        with self.session(action="check") as (channel, ticket):
            hello = self.hello("check", ticket)
            channel.send(hello)
            challenge = channel.receive(v2.deadline(3))
            channel.send(hello)
            self.assertEqual(challenge, channel.receive(v2.deadline(3)))
            bad = {"kind": "proof", "signature": v2.sign(v2.canonical(challenge["fields"]),
                                                         self.keys / "stranger", v2.OPERATOR_NS)}
            good = {"kind": "proof", "signature": v2.sign(v2.canonical(challenge["fields"]),
                                                          self.keys / "operator", v2.OPERATOR_NS)}
            channel.send(bad)
            channel.send(good)
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "signature rejected")
        self.assertIsNone(self.store.read("ticket"))
        self.assertIsNone(self.store.read("check"))
        self.run_native.assert_not_called()

    def test_wrong_host_pin_produces_no_proof_or_native_call(self):
        with self.session(action="check") as (channel, ticket):
            with self.assertRaisesRegex(v2.Rejected, "rango-pixel signature rejected"):
                self.exchange(channel, "check", ticket, pin="stranger")
        self.assertIsNone(self.store.read("check"))
        self.run_native.assert_not_called()

    def test_wrong_verb_ends_armed_round(self):
        with self.session(action="check") as (channel, ticket):
            channel.send(self.hello("request", ticket))
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "armed verb")
        self.assertIsNone(self.store.read("ticket"))
        self.run_native.assert_not_called()

    def test_expired_ticket_and_previous_invocation_replay(self):
        with self.session(action="check") as (channel, ticket):
            with self.store.lock():
                self.store.write("ticket", {**ticket, "expires_ns": v2.now() - 1})
            channel.send(self.hello("check", ticket))
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "ticket expired")
        with self.session(NEXT, "check") as (channel, _):
            channel.send(self.hello("check", ticket))
            with self.assertRaises((OSError, v2.Rejected)):
                channel.receive(v2.deadline(3))
        self.assertRegex(str(self.worker_failures[0]), "ticket expired")
        self.run_native.assert_not_called()

    def test_noise_and_prefixed_malformed_frames_end_round(self):
        for wire, error in ((b"x\r\n" * 13, "noise limit"), (b"x" * 1025 + b"\n", "noise limit"),
                            (b"x" * 4097, "input frame exceeds"), (b"\n" + v2.PREFIX + b'{"a": 0}\n',
                                                                  "noncanonical ACM")):
            with self.subTest(error=error, wire_len=len(wire)):
                with self.session() as (channel, _):
                    os.write(channel.output, wire)
                    with self.assertRaises((OSError, v2.Rejected)):
                        channel.receive(v2.deadline(3))
                self.assertRegex(str(self.worker_failures[0]), error)
        self.run_native.assert_not_called()

    def test_result_loss_does_not_repeat_request_and_cached_result_survives(self):
        self.enable_request()
        self.armed_check()
        send = v2.Channel.send

        def disappear(channel, msg):
            if msg["kind"] == "result":
                raise OSError("fixture cable disconnected before signed result")
            send(channel, msg)

        with patch.object(v2.Channel, "send", disappear):
            with self.session(NEXT, "request") as (channel, ticket):
                with self.assertRaises((OSError, v2.Rejected)):
                    self.exchange(channel, "request", ticket)
        self.run_native.assert_called_once_with("request")
        with self.assertRaisesRegex(v2.Rejected, "already dispatched"):
            with self.session("c" * 32, "request"):
                pass
        with self.session("e" * 32) as (channel, _):
            result = self.exchange(channel, "check")
        self.assertEqual(result["last_request"]["record"]["code"], 1)
        self.run_native.assert_called_once_with("request")

    def test_missing_signed_result_reports_unknown_dispatch(self):
        self.enable_request()
        self.armed_check()
        self.run_native.side_effect = OSError("fixture process interrupted after dispatch")
        with self.session(NEXT, "request") as (channel, ticket):
            with self.assertRaises((OSError, v2.Rejected)):
                self.exchange(channel, "request", ticket)
        with self.session("c" * 32) as (channel, _):
            checked = self.exchange(channel, "check")
        self.assertIsNone(checked["last_request"])
        self.assertIn("no signed result", checked["diagnostic"])
        with self.assertRaisesRegex(v2.Rejected, "already dispatched"):
            with self.session("e" * 32, "request"):
                pass
        self.run_native.assert_called_once_with("request")

    @contextmanager
    def ssh_arm(self, machine):
        pid = os.getpid()
        self.store.offer(BOOT, NEXT, pid, 17)
        machine.identity = Mock(return_value=BOOT)
        machine.idle_modem = Mock()
        machine.watchdogs_ready = Mock()
        machine.quiet_jobs = Mock()
        machine.verify_rfkill_conditions = Mock()
        machine.ctl = Mock(return_value=f"MainPID={pid}\nInvocationID={NEXT}")
        read_text = Path.read_text

        def cgroup(path):
            return v2.CGROUP if path == Path(f"/proc/{pid}/cgroup") else read_text(path)

        with patch.object(v2, "RUNTIME", self.store.path), patch.object(v2, "RESTORE", self.restore), \
                patch.object(v2.os, "geteuid", return_value=0), \
                patch.object(v2, "process_start", return_value=17), patch.object(Path, "read_text", cgroup), \
                patch.object(v2, "managed", return_value={"Machine": lambda: machine}):
            yield

    def test_request_arm_refusal_keeps_check_grant_and_issues_no_ticket(self):
        self.enable_request()
        self.armed_check()
        grant = self.store.read("check")
        for error in (v2.Rejected("swap still active or unknown"), OSError("fixture: /proc/swaps unavailable")):
            with self.subTest(error=error):
                machine = SimpleNamespace(root=Mock(side_effect=error))
                with self.ssh_arm(machine), redirect_stdout(io.StringIO()) as output:
                    with self.assertRaises(type(error)):
                        v2.arm("request")
                machine.root.assert_called_once_with(before_drain=True)
                self.assertEqual(self.store.read("check"), grant)
                self.assertIsNone(self.store.read("ticket"))
                self.assertIsNone(self.store.read("request-attempt"))
                self.assertEqual(output.getvalue(), "")
        self.run_native.assert_not_called()

    def test_ssh_check_does_not_apply_request_root_preflight(self):
        machine = SimpleNamespace(root=Mock(side_effect=v2.Rejected("swap still active or unknown")))
        with self.ssh_arm(machine), redirect_stdout(io.StringIO()) as output:
            v2.arm("check")
        self.assertIn('"action":"check"', output.getvalue())
        machine.root.assert_not_called()
        self.run_native.assert_not_called()

    def test_exact_native_root_preflight_blocks_swap_and_accepts_header_only(self):
        helper = NATIVE_FIXTURE
        self.assertEqual(hashlib.sha256(helper.read_bytes()).hexdigest(), v2.NATIVE_HASHES[-1])
        native = runpy.run_path(str(helper))
        machine = native["Machine"]()
        root_dev = os.stat("/").st_dev
        dev = f"{os.major(root_dev)}:{os.minor(root_dev)}"
        header = "Filename\tType\tSize\tUsed\tPriority\n"
        proc = {"/proc/self/mountinfo": f"1 0 {dev} / / rw - ext4 /dev/sda35 rw\n"
                "2 1 0:42 / /run rw - tmpfs tmpfs rw\n",
                f"/sys/dev/block/{dev}/uevent": "DEVNAME=sda35\nPARTNAME=userdata\n"}
        machine.text = proc.__getitem__
        self.enable_request()
        self.armed_check()
        grant = self.store.read("check")
        with self.ssh_arm(machine), redirect_stdout(io.StringIO()) as output:
            for swaps in (header + "/dev/zram0 partition 6291456 0 100\n", "", "unexpected header\n"):
                with self.subTest(swaps=swaps):
                    proc["/proc/swaps"] = swaps
                    with self.assertRaisesRegex(native["Refused"], "swap still active or unknown"):
                        v2.arm("request")
                    self.assertIsNone(self.store.read("ticket"))
                    self.assertEqual(self.store.read("check"), grant)
                    self.assertEqual(output.getvalue(), "")
            proc["/proc/swaps"] = header
            v2.arm("request")
        self.assertIn('"action":"request"', output.getvalue())
        self.assertIsNone(self.store.read("check"))
        self.assertIsNone(self.store.read("request-attempt"))
        self.run_native.assert_not_called()

    def signed_activation_refusal(self, scans, phase, mode, rfkill=False):
        native_fixture = runpy.run_path(str(HERE / "test-native.py"))
        fixture = native_fixture["Fixture"]()
        fixture.identity = Mock(return_value=BOOT)
        fixture.activation_results = scans.copy()
        if rfkill:
            fixture.rfkill_active = native_fixture["RFKILL_UNITS"]
        fixture.restart2 = Mock()
        native_request = native_fixture["run"]
        subprocess_run = subprocess.run
        self.enable_request()
        self.armed_check()

        def capture_native(args, *positional, **kwargs):
            if args != [NATIVE_FIXTURE, "request"]:
                return subprocess_run(args, *positional, **kwargs)
            with patch.dict(native_request.__globals__, RUN=self.store.path, STATE=self.restore), \
                    patch.dict(os.environ, {"INVOCATION_ID": self.offer["invocation"]}):
                try:
                    native_request(fixture, "request")
                except native_fixture["Refused"] as error:
                    return subprocess.CompletedProcess(args, 1, f"rango-fastboot-native: {error}\n".encode())
            raise AssertionError("injected native guard did not refuse")

        self.run_native.side_effect = v2.run_native
        with patch.object(v2, "NATIVE", NATIVE_FIXTURE), patch.object(v2, "signal") as signal, \
                patch.object(v2.subprocess, "run", side_effect=capture_native):
            with self.session(NEXT, "request") as (channel, ticket):
                result = self.exchange(channel, "request", ticket)
            signal.signal.assert_called_once()
        expected_names = ", ".join(scans[-1][:2])
        self.assertEqual(self.worker_failures, [])
        self.assertEqual(result["code"], 1)
        self.assertEqual(result["diagnostic"], f"rango-fastboot-native: {phase}: activation units still "
                                               f"active ({len(scans[-1])}): {expected_names}"
                                               + (" (+1 more)" if len(scans[-1]) == 3 else ""))
        self.assertEqual(result["rfkill_drain"]["socket_listed"], rfkill)
        self.assertTrue(result["rfkill_drain"]["socket_requested"])
        self.assertEqual(result["rfkill_drain"]["stop_returncode"], 0)
        self.assertIn("ActiveState", result["rfkill_drain"]["at_refusal"])
        self.assertEqual(result["restore"]["predecessor"], NEXT)
        self.assertEqual(fixture.mode, mode)
        fixture.restart2.assert_not_called()
        if rfkill:
            self.assertEqual(fixture.events[:2], [("disarm",), ("isolate", "rango-fastboot-maintenance.target")])
            self.assertEqual(fixture.events[2][-2:], fixture.rfkill_active)
        with self.session("c" * 32) as (channel, _):
            check = self.exchange(channel, "check")
        self.assertEqual(check["last_request"]["record"], result)
        self.run_native.assert_called_once_with("request")

    def test_signed_activation_refusal_after_drain(self):
        self.signed_activation_refusal([["systemd-journald-dev-log.socket", "systemd-udevd-kernel.socket",
                                         "fstrim.timer"]], "after drain", "rw")

    def test_signed_activation_refusal_after_root_read_only_verification(self):
        self.signed_activation_refusal([[], ["systemd-userdbd.socket", "proc-sys-fs-binfmt_misc.automount"]],
                                       "after root read-only verification", "ro")

    def test_signed_rfkill_refusal_still_active_after_drain(self):
        self.signed_activation_refusal([["systemd-rfkill.socket"]], "after drain", "rw", rfkill=True)

    def test_signed_rfkill_refusal_after_reactivation(self):
        self.signed_activation_refusal([[], ["systemd-rfkill.socket"]],
                                       "after root read-only verification", "ro", rfkill=True)

    def resume_for_return(self, uncertain=False, late=False):
        native_fixture = runpy.run_path(str(HERE / "test-native.py"))
        fixture = native_fixture["Fixture"]()
        fixture.identity = Mock(return_value=BOOT)
        fixture.activation_results = [] if uncertain else [["systemd-rfkill.socket"]]
        if late:
            fixture.activation_results.insert(0, [])
        fixture.restart_error = errno.EUCLEAN if uncertain else None
        native_request = native_fixture["run"]
        self.enable_request()
        self.armed_check()

        def execute(action):
            with patch.dict(native_request.__globals__, RUN=self.store.path, STATE=self.restore), \
                    patch.dict(os.environ, {"INVOCATION_ID": self.offer["invocation"]}), redirect_stdout(io.StringIO()):
                try:
                    native_request(fixture, action)
                except (native_fixture["Refused"], OSError) as exc:
                    return 1, str(exc)
            return 0, "Original root mode verified"

        self.run_native.side_effect = execute
        with self.session(NEXT, "request") as (channel, ticket):
            request = self.exchange(channel, "request", ticket)
        self.assertEqual(request["code"], 1)
        with self.session("c" * 32) as (channel, _):
            resume = self.exchange(channel, "resume", restore=request["restore"])
        self.assertEqual(self.worker_failures, [])
        self.assertEqual(resume["code"], 0)
        self.assertIsNone(resume["restore"])
        self.assertFalse(self.restore.exists())
        self.assertEqual(fixture.mode, "rw")
        return resume, fixture

    def return_scope_for(self, resume):
        return {"permit": resume["permit"], "profile": resume["profile"],
                "resume": hashlib.sha256(v2.canonical(resume)).hexdigest()}

    def test_return_permit_binds_signed_resume_and_is_spent_once(self):
        resume, fixture = self.resume_for_return()
        scope = self.return_scope_for(resume)
        proof = {"boot_id": BOOT, "nonce": "d" * 64}
        start = Mock(return_value=proof)
        with self.session("d" * 32, start_proof=start) as (channel, _):
            taken = self.exchange(channel, "return-linux", return_scope=scope)
        self.assertEqual(taken["proof"], proof)
        start.assert_called_once()
        self.assertEqual(start.call_args.args[1]["outcome"], "pre-rsbm-refusal")
        self.assertEqual(start.call_args.args[1]["phase"], "after drain")
        self.assertNotIn(("RESTART2", "bootloader"), fixture.events)
        with self.session("e" * 32, start_proof=start) as (channel, _):
            replay = self.exchange(channel, "return-linux", return_scope=scope)
        self.assertIn("missing, expired or spent", replay["diagnostic"])
        self.assertEqual(replay["code"], 1)
        start.assert_called_once()
        self.assertEqual([call.args for call in self.run_native.call_args_list], [("request",), ("resume",)])

    def test_return_refuses_wrong_boot_or_changed_resume_digest(self):
        resume, _ = self.resume_for_return()
        scope = self.return_scope_for(resume)
        other_boot = "98765432-9abc-4def-8123-456789abcdef"
        start = Mock()
        for boot, offered_scope in ((other_boot, scope), (BOOT, {**scope, "resume": "a" * 64}),
                                    (BOOT, {**scope, "profile": "b" * 64})):
            with self.subTest(boot=boot), self.session("d" * 32, boot=boot, start_proof=start) as (channel, _):
                refused = self.exchange(channel, "return-linux", boot=boot, return_scope=offered_scope)
                self.assertEqual(refused["code"], 1)
                self.assertIn("missing, expired or spent", refused["diagnostic"])
        start.assert_not_called()
        self.assertIsNone(self.store.read("return-spent"))

    def test_post_rsbm_uncertainty_can_resume_but_grants_no_return(self):
        resume, fixture = self.resume_for_return(uncertain=True)
        self.assertIn(("RESTART2", "bootloader"), fixture.events)
        self.assertNotIn("permit", resume)
        self.assertIsNone(self.store.read("return-permit"))
        self.assertEqual(self.store.read("return-outcome.json")["outcome"], "restart2-entered")
        self.assertIsNone(self.store.read("return-resume.json"))

    def test_return_permit_after_read_only_guard_requires_completed_rw_resume(self):
        resume, fixture = self.resume_for_return(late=True)
        self.assertIn("permit", resume)
        self.assertEqual(self.store.read("return-resume.json")["phase"], "after root read-only verification")
        self.assertIn(("remount", "ro"), fixture.events)
        self.assertIn(("remount", "rw"), fixture.events)
        self.assertNotIn(("RESTART2", "bootloader"), fixture.events)

    def test_return_wrong_signing_key_does_not_open_socket(self):
        resume, _ = self.resume_for_return()
        start = Mock()
        with self.session("d" * 32, start_proof=start) as (channel, _):
            with self.assertRaises((OSError, v2.Rejected)):
                self.exchange(channel, "return-linux", operator="stranger", return_scope=self.return_scope_for(resume))
        self.assertRegex(str(self.worker_failures[0]), "rango-operator signature rejected")
        start.assert_not_called()
        with self.session("e" * 32) as (channel, _):
            self.assertEqual(self.exchange(channel, "check")["code"], 0)

    def test_return_timeout_is_signed_and_acm_remains_available(self):
        resume, _ = self.resume_for_return()
        start = Mock(side_effect=subprocess.TimeoutExpired("proof startup fixture", 5))
        with self.session("d" * 32, start_proof=start) as (channel, _):
            timed_out = self.exchange(channel, "return-linux", return_scope=self.return_scope_for(resume))
        self.assertEqual(timed_out["code"], 1)
        self.assertIn("timed out", timed_out["diagnostic"])
        self.assertIsNotNone(self.store.read("return-spent"))
        with self.session("e" * 32) as (channel, _):
            self.assertEqual(self.exchange(channel, "check")["code"], 0)
        start.assert_called_once()

    def test_ncm_rejects_missing_address_and_wrong_interface(self):
        link = {"ifname": "usb0", "flags": ["UP"], "addr_info": [
            {"family": "inet", "local": "172.16.42.1", "prefixlen": 24}]}
        route = {"dev": "usb0", "dst": "172.16.42.2", "from": "172.16.42.1"}
        v2.validate_ncm([link], [route], "1\n")
        for links, routes, error in (([{**link, "addr_info": []}], [route], "missing 172.16.42.1"),
                                     ([{**link, "ifname": "wlan0"}], [route], "expected live usb0"),
                                     ([link], [{**route, "dev": "wlan0"}], "peer route must use usb0")):
            with self.subTest(error=error), self.assertRaisesRegex(v2.Rejected, error):
                v2.validate_ncm(links, routes, "1")

    def test_fixed_proof_wrong_peer_wrong_boot_expiry_and_replay(self):
        proof = {"boot_id": BOOT, "nonce": "d" * 64}
        self.store.write("usb-proof", {**proof, "expires_ns": v2.deadline(3)})
        expected = "172.16.42.2 32768 172.16.42.1 22"
        with self.assertRaisesRegex(v2.Rejected, "peer or local endpoint differs"):
            v2.fixed_proof(self.store, BOOT, "192.168.10.2 32768 172.16.42.1 22")
        with self.assertRaisesRegex(v2.Rejected, "missing, expired"):
            v2.fixed_proof(self.store, "98765432-9abc-4def-8123-456789abcdef", expected)
        self.assertEqual(v2.fixed_proof(self.store, BOOT, expected), proof)
        with self.assertRaisesRegex(v2.Rejected, "already used"):
            v2.fixed_proof(self.store, BOOT, expected)
        self.store.delete("proof-observed")
        self.store.write("usb-proof", {**proof, "expires_ns": v2.now() - 1})
        with self.assertRaisesRegex(v2.Rejected, "expired"):
            v2.fixed_proof(self.store, BOOT, expected)

    def test_usb_probe_does_not_accept_ssh_key_rejection_as_success(self):
        proof = {"boot_id": BOOT, "nonce": "d" * 64}
        with patch.object(v2.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 255, v2.canonical(proof))) as command:
            with self.assertRaisesRegex(v2.Rejected, "USB SSH proof failed"):
                v2.probe_usb_proof(proof, self.keys / "operator", self.keys / "known_hosts")
        argv = command.call_args.args[0]
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertEqual(argv[argv.index("-b") + 1], "172.16.42.2")
        self.assertEqual(argv[-1], "root@172.16.42.1")

    def test_proof_profile_fails_closed_and_preserves_locked_root_pam(self):
        with self.assertRaisesRegex(v2.Rejected, "no audited Rango proof-only shell/PAM"):
            v2.verify_proof_profile()
        config = v2.proof_config(self.store.path)
        for setting in ("UsePAM yes", "PAMServiceName rango-return-proof", "PermitRootLogin prohibit-password",
                        "AuthenticationMethods publickey", "PasswordAuthentication no",
                        "KbdInteractiveAuthentication no", "PermitTTY no", "DisableForwarding yes",
                        "PermitUserRC no", f"ForceCommand /usr/bin/python3 {v2.SCRIPT} proof-response"):
            self.assertIn(setting + "\n", config)

    @contextmanager
    def usb_start_fixture(self):
        mount = [1, 2, 3]
        flags = 0
        receipt = {"boot": BOOT, "mount": mount, "flags": flags}
        machine = Mock()
        machine.identity.return_value = BOOT
        machine.root.return_value = SimpleNamespace(identity=mount, flags=flags, is_mode=lambda mode: mode == "rw")
        machine.active_units.side_effect = lambda *units: (
            ["rango-fastboot-maintenance.target"] if units == ("rango-fastboot-maintenance.target",) else [])
        machine.text.return_value = "1\n"
        link = {"ifname": "usb0", "flags": ["UP"], "addr_info": [
            {"family": "inet", "local": "172.16.42.1", "prefixlen": 24}]}
        route = {"dev": "usb0", "dst": "172.16.42.2", "from": "172.16.42.1"}
        (self.store.path / "allowed_signers").write_text(
            "rango-operator " + (self.keys / "operator.pub").read_text())
        with patch.object(v2, "managed", return_value={"Machine": lambda: machine}), \
                patch.object(v2.subprocess, "check_output", side_effect=[v2.canonical([link]), v2.canonical([route])]), \
                patch.object(v2, "verify_proof_units"), patch.object(v2, "ADMIN_KEYS", self.keys / "operator.pub"):
            yield receipt

    def test_unreviewed_pam_profile_never_starts_listener(self):
        with self.usb_start_fixture() as receipt, patch.object(v2.subprocess, "run") as command:
            with self.assertRaisesRegex(v2.Rejected, "no audited Rango proof-only shell/PAM"):
                v2.start_usb_proof(self.store, receipt)
        command.assert_not_called()
        self.assertIsNone(self.store.read("usb-proof"))
        self.assertFalse((self.store.path / "proof-sshd.conf").exists())

    def test_startup_timeout_invalidates_proof_and_only_stops_proof_units(self):
        def commands(args, **kwargs):
            if "start" in args:
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            return subprocess.CompletedProcess(args, 0)

        with self.usb_start_fixture() as receipt, patch.object(v2, "verify_proof_profile"), \
                patch.object(v2.os.path, "lexists", return_value=False), \
                patch.object(v2.subprocess, "run", side_effect=commands) as command:
            with self.assertRaises(subprocess.TimeoutExpired):
                v2.start_usb_proof(self.store, receipt)
        self.assertEqual(command.call_args.args[0],
                         ["/usr/bin/systemctl", "--no-block", "stop", v2.PROOF_SOCKET, v2.PROOF_LEASE])
        self.assertEqual(command.call_count, 3)
        self.assertIsNone(self.store.read("usb-proof"))

    def test_ssh_uses_explicit_device_pin(self):
        args = (self.keys / "operator", self.keys / "known_hosts")
        with patch.object(v2.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"{}")) as run:
            v2.fetch_ticket("root@rango-fixture", "check", *args)
        command = run.call_args.args[0]
        self.assertIn("GlobalKnownHostsFile=/dev/null", command)
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("HostKeyAlgorithms=ssh-ed25519", command)
        self.assertIn(f"UserKnownHostsFile={args[1]}", command)
        self.assertEqual(command[-4:], ["/usr/bin/python3", str(v2.SCRIPT), "arm", "check"])

    def test_ssh_request_refusal_surfaces_native_diagnostic(self):
        refusal = SimpleNamespace(returncode=1, stderr=b"rango-acm-rendezvous: swap still active or unknown\n",
                                  stdout=b'{"token":"ignore-after-refusal"}')
        with patch.object(v2.subprocess, "run", return_value=refusal):
            with self.assertRaisesRegex(v2.Rejected, "SSH arming failed.*swap still active or unknown"):
                v2.fetch_ticket("root@rango-fixture", "request", self.keys / "operator", self.keys / "known_hosts")


if __name__ == "__main__":
    unittest.main(verbosity=2)
