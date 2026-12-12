#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""One signed ACM maintenance verb, with SSH-backed readiness for requests."""

import argparse
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import termios
import time
import tty


VERBS = ("check", "request", "resume", "return-linux")
PROTOCOL = "rango-acm-fastboot-return-prototype"
SERVER_NS = "rango-acm-server-v2@omamobile"
OPERATOR_NS = "rango-acm-operator-v2@omamobile"
RESUME_NS = "rango-acm-resume-v2@omamobile"
RETURN_NS = "rango-acm-return-v1@omamobile"
RESULT_NS = "rango-acm-result-v2@omamobile"
UNIT = "rango-fastboot-console.service"
CONSOLE = "/dev/ttyGS0"
CGROUP = f"0::/system.slice/{UNIT}"
HOST_KEY = Path("/etc/ssh/ssh_host_ed25519_key")
ADMIN_KEYS = Path("/root/.ssh/authorized_keys")
RUNTIME = Path("/run/rango-fastboot-return")
SCRIPT = RUNTIME / "rango-acm-rendezvous.py"
RESTORE = Path("/run/rango-fastboot-native/root.json")
DROPIN = Path(f"/run/systemd/system/{UNIT}.d/86-return-prototype.conf")
DROPIN_DATA = f"[Service]\nExecStart=\nExecStart=/usr/bin/python3 {SCRIPT} serve\nStandardError=null\n"
NATIVE = Path("/usr/bin/rango-fastboot-native")
# The native helper releases this tool drives: 0.1.1-13 (the d120 pair
# only, with the runtime watchdog taken off by the helper itself) and
# 0.1.1-14 (the same helper pairing the d120 kernel and K1). Each hash pins
# exactly that file; both have watchdogs_ready().
NATIVE_HASHES = (
    "b02aae9e2dbd7fa941d830b6d5b37305a71f912ef587847fd94cc255dee010e8",  # 0.1.1-13
    "10af969bb976a9a541be0f22411102b42459460d9d30e4a91fc25e402ea66e86",  # 0.1.1-14
)
PREFIX = b"RANGO-RETURN1 "
MAX_LINE = 4096
NOISE_BYTES = 1024
NOISE_LINES = 12
OFFER_SECONDS = 75
TICKET_SECONDS = 30
CHECK_SECONDS = 180
PERMIT_SECONDS = 120
PROOF_SECONDS = 30
PROOF_SOCKET = "rango-return-proof.socket"
PROOF_LEASE = "rango-return-proof-lease.service"
USB_DEVICE = "usb0"
USB_LOCAL = "172.16.42.1"
USB_PEER = "172.16.42.2"
UNIT_PINS = {
    PROOF_SOCKET: "d4d0a98eccd6abe79938314f6bc4f47c7513b4a1755444753a0329706e19ee9d",
    PROOF_LEASE: "c3bd3893ece50ff7eaab69dc88f157a463a4b30c5d333291cd4a8acd90ebf11c",
    "rango-return-proof@.service": "33fc4893cb89243cc6712a54f659eb4c5a39de1c072af6a6b216f0eb30f183af",
}


class Rejected(RuntimeError):
    pass


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


def key_line(text):
    fields = text.strip().split(maxsplit=2)
    require(len(fields) >= 2 and fields[0] == "ssh-ed25519", "requires one unrestricted Ed25519 public key")
    wire = base64.b64decode(fields[1], validate=True)
    require(len(wire) == 51 and wire[:19] == b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20",
            "malformed Ed25519 key")
    require("\n" not in text.strip(), "requires one public key line")
    return " ".join(fields[:2])


def managed():
    require(hashlib.sha256(NATIVE.read_bytes()).hexdigest() in NATIVE_HASHES,
            "installed native helper differs from the paired rfkill inhibition prototype")
    return runpy.run_path(str(NATIVE))


def setup(operator_pub, enable_request):
    require(os.geteuid() == 0, "activation requires an already authenticated root administrator")
    key = key_line(operator_pub.read_text())
    require(any(line.split()[:2] == key.split() for line in ADMIN_KEYS.read_text().splitlines()),
            "operator key is absent from root authorized_keys or carries restrictions")
    require(HOST_KEY.is_file(), "existing Ed25519 SSH host key is missing")
    ns = managed()
    machine = ns["Machine"]()
    machine.require_run_tmpfs(ns["mount_table"](machine.text("/proc/self/mountinfo")))
    machine.identity()
    require(stat.S_ISCHR(Path(CONSOLE).stat().st_mode), "no ttyGS0 ACM console")
    require(not Path(f"/run/systemd/system/{UNIT}.d/85-ssh-rendezvous.conf").exists(),
            "the existing ACM activation must be removed before using the prototype")
    machine.idle_modem()
    machine.watchdogs_ready()
    machine.quiet_jobs()
    require(not machine.active_units(UNIT), "maintenance console is already active")
    RUNTIME.mkdir(mode=0o700)
    script = SCRIPT
    signer = RUNTIME / "allowed_signers"
    installed = False
    reload_attempted = False
    start_attempted = False
    try:
        script.write_bytes(Path(__file__).read_bytes())
        script.chmod(0o500)
        signer.write_text(f"rango-operator {key}\n")
        signer.chmod(0o400)
        if enable_request:
            (RUNTIME / "requests-enabled").touch(mode=0o400)
        DROPIN.parent.mkdir(parents=True, exist_ok=True)
        with DROPIN.open("x", encoding="ascii") as output:
            installed = True
            output.write(DROPIN_DATA)
        reload_attempted = True
        machine.ctl("daemon-reload")
        start_attempted = True
        machine.ctl("start", UNIT)
        require(machine.active_units(UNIT) == [UNIT], "ACM authentication unit did not start")
    except Exception:
        if start_attempted:
            try:
                machine.ctl("stop", UNIT)
            except (OSError, subprocess.SubprocessError):
                pass
        if installed:
            DROPIN.unlink()
        shutil.rmtree(RUNTIME)
        if reload_attempted:
            machine.ctl("daemon-reload")
        raise
    print(f"ACM authentication armed for this boot. Request admission enabled: {enable_request}.")


def canonical(fields):
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def nonce(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value), "malformed challenge nonce")
    return value


def now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def deadline(seconds):
    return now() + seconds * 1_000_000_000


def boot_id(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", value),
            "malformed boot ID")
    return value


def invocation(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value), "malformed unit invocation")
    return value


def process_start(pid):
    text = Path(f"/proc/{pid}/stat").read_text()
    return int(text[text.rfind(")") + 2:].split()[19])


class Store:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def lock(self):
        fd = os.open(self.path / "lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def read(self, name):
        try:
            return json.loads((self.path / name).read_bytes())
        except FileNotFoundError:
            return None

    def write(self, name, value):
        # All writers hold the store lock. Rename publishes a complete record.
        pending = self.path / f".{name}.pending"
        pending.write_bytes(canonical(value) + b"\n")
        os.replace(pending, self.path / name)

    def delete(self, name):
        (self.path / name).unlink(missing_ok=True)

    def offer(self, boot, run_id, pid, start):
        offer = {"boot_id": boot_id(boot), "invocation": invocation(run_id), "offer": secrets.token_hex(32),
                 "pid": pid, "start": start, "expires_ns": deadline(OFFER_SECONDS)}
        with self.lock():
            self.write("offer", offer)
            self.delete("ticket")
        return offer

    def close(self, offer):
        with self.lock():
            if self.read("offer") == offer:
                self.delete("offer")
                self.delete("ticket")

    def arm(self, offer, action):
        with self.lock():
            require(action in ("check", "request") and self.read("offer") == offer and now() < offer["expires_ns"],
                    "no live ACM offer")
            require(not self.read("ticket"), "this ACM invocation was already armed")
            if action == "request":
                require((self.path / "requests-enabled").is_file(), "this activation is CHECK-only")
                require(not self.read("request-attempt"), "a request was already dispatched this boot")
                check = self.read("check")
                require(check and check["boot_id"] == offer["boot_id"] and now() < check["expires_ns"] and
                        check["offer"] != offer["offer"], "a fresh SSH-armed signed check is required")
                self.delete("check")
            ticket = {"boot_id": offer["boot_id"], "invocation": offer["invocation"], "offer": offer["offer"],
                      "action": action, "token": secrets.token_hex(32),
                      "expires_ns": min(offer["expires_ns"], deadline(TICKET_SECONDS))}
            self.write("ticket", ticket)
            return ticket

    def authorize(self, offer, hello, consume=False):
        with self.lock():
            require(self.read("offer") == offer and now() < offer["expires_ns"], "ACM offer expired or changed")
            ticket = self.read("ticket")
            if hello["token"] is None:
                require(ticket is None, "this offer is reserved for an armed round")
            else:
                require(ticket and ticket["action"] == hello["action"] and ticket["token"] == hello["token"] and
                        ticket["offer"] == offer["offer"] and ticket["invocation"] == offer["invocation"] and
                        ticket["boot_id"] == offer["boot_id"] and now() < ticket["expires_ns"],
                        "ACM ticket expired or differs from the armed verb or invocation")
            if hello["action"] == "request":
                require((self.path / "requests-enabled").is_file(), "this activation is CHECK-only")
            if consume:
                self.delete("offer")
                self.delete("ticket")
            return ticket["expires_ns"] if ticket else offer["expires_ns"]


def arm(action):
    require(os.geteuid() == 0, "arming requires the authenticated root SSH session")
    machine = managed()["Machine"]()
    boot = machine.identity()
    if action == "request":
        machine.idle_modem()
        machine.watchdogs_ready()
        machine.quiet_jobs()
        machine.verify_rfkill_conditions()
        require(not os.path.lexists(RESTORE.parent / "rfkill-inhibit"), "prior rfkill inhibition marker exists")
    store = Store(RUNTIME)
    offer = store.read("offer")
    require(offer and offer["boot_id"] == boot, "no ACM offer for this boot")
    owner = machine.ctl("show", "-p", "MainPID", "-p", "InvocationID", UNIT)
    unit_fields = dict(line.split("=", 1) for line in owner.splitlines())
    pid = offer["pid"]
    require(unit_fields == {"MainPID": str(pid), "InvocationID": offer["invocation"]} and
            process_start(pid) == offer["start"] and
            Path(f"/proc/{pid}/cgroup").read_text().strip() == CGROUP, "ACM unit invocation changed")
    if action == "request":
        # Reuse the pinned native preflight, including its /proc/swaps check,
        # before consuming the CHECK grant or issuing a REQUEST ticket.
        root = machine.root(before_drain=True)
        require(root.is_mode("rw") or root.is_mode("ro"), "root mount and superblock have different write modes")
    print(canonical(store.arm(offer, action)).decode("ascii"))


def restore_scope(store, offer, restore_path):
    binding = store.read("restore")
    if binding is None:
        return None
    try:
        data = restore_path.read_bytes()
    except FileNotFoundError:
        return None
    require(binding["boot_id"] == offer["boot_id"] and json.loads(data)["boot"] == offer["boot_id"] and
            hashlib.sha256(data).hexdigest() == binding["digest"], "restore record changed")
    return {"predecessor": invocation(binding["predecessor"]), "digest": nonce(binding["digest"])}


def hello_fields(hello):
    require(isinstance(hello, dict) and hello.get("action") in VERBS, "unsupported hello")
    action = hello["action"]
    keys = {"kind", "action", "nonce", "token", "restore"}
    require(set(hello) == (keys | {"return"} if action == "return-linux" else keys) and
            hello["kind"] == "hello", "unsupported hello")
    nonce(hello["nonce"])
    if hello["token"] is not None:
        nonce(hello["token"])
    if action == "resume":
        scope = hello["restore"]
        require(hello["token"] is None and isinstance(scope, dict) and set(scope) == {"predecessor", "digest"},
                "resume requires the recorded restore scope and no SSH ticket")
        invocation(scope["predecessor"])
        nonce(scope["digest"])
    else:
        require(hello["restore"] is None and (action != "request" or hello["token"] is not None),
                "request requires an SSH ticket and no restore scope")
    if action == "return-linux":
        require(hello["token"] is None, "return uses ACM without an SSH ticket")
        validate_return_scope(hello["return"])


def transcript(hello, offer, server_nonce):
    hello_fields(hello)
    fields = {"protocol": PROTOCOL, "action": hello["action"], "boot_id": boot_id(offer["boot_id"]),
            "invocation": invocation(offer["invocation"]), "offer": nonce(offer["offer"]),
            "client_nonce": hello["nonce"], "server_nonce": nonce(server_nonce), "token": hello["token"],
            "restore": hello["restore"], "tty": CONSOLE, "unit": UNIT}
    if hello["action"] == "return-linux":
        fields["return"] = hello["return"]
    return fields


def operator_ns(action):
    return {"resume": RESUME_NS, "return-linux": RETURN_NS}.get(action, OPERATOR_NS)


def sign(payload, key, namespace):
    result = subprocess.run(["/usr/bin/ssh-keygen", "-Y", "sign", "-f", str(key), "-n", namespace],
                            input=payload, capture_output=True, timeout=30)
    require(result.returncode == 0 and result.stdout.startswith(b"-----BEGIN SSH SIGNATURE-----\n"),
            "SSH signature could not be produced")
    return base64.b64encode(result.stdout).decode("ascii")


def verify(payload, signature, allowed, identity, namespace, scratch=None):
    require(isinstance(signature, str) and len(signature) <= 3072, "malformed SSH signature")
    with tempfile.NamedTemporaryFile(dir=scratch) as file:
        file.write(base64.b64decode(signature, validate=True))
        file.flush()
        result = subprocess.run(["/usr/bin/ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", identity,
                                 "-n", namespace, "-s", file.name], input=payload, capture_output=True, timeout=10)
    require(result.returncode == 0, f"{identity} signature rejected")


@contextmanager
def raw(fd):
    original = termios.tcgetattr(fd)
    tty.setraw(fd, termios.TCSANOW)
    try:
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, original)


class Channel:
    def __init__(self, input_fd, output_fd):
        self.input = input_fd
        self.output = output_fd
        os.set_blocking(input_fd, False)
        if output_fd != input_fd:
            os.set_blocking(output_fd, False)
        self.pending = bytearray()
        self.noise_bytes = 0
        self.noise_lines = 0

    def send(self, message):
        line = PREFIX + canonical(message)
        require(len(line) <= MAX_LINE, "ACM output frame exceeds limit")
        pending = memoryview(b"\n" + line + b"\n")
        end = deadline(10)
        while pending:
            left = (end - now()) / 1e9
            require(left > 0 and select.select([], [self.output], [], left)[1], "ACM write timed out")
            try:
                written = os.write(self.output, pending[:512])
            except BlockingIOError:
                continue
            require(written > 0, "ACM write did not progress")
            pending = pending[written:]

    def receive(self, end):
        while True:
            left = (end - now()) / 1e9
            require(left > 0, "ACM receive timed out")
            boundary = self.pending.find(b"\n")
            require(boundary <= MAX_LINE, "ACM input frame exceeds limit")
            if boundary < 0:
                require(len(self.pending) <= MAX_LINE, "ACM input frame exceeds limit")
                require(select.select([self.input], [], [], left)[0], "ACM receive timed out")
                try:
                    chunk = os.read(self.input, 512)
                except BlockingIOError:
                    continue
                require(chunk, "ACM closed")
                self.pending.extend(chunk)
                continue
            line = bytes(self.pending[:boundary]).removesuffix(b"\r")
            del self.pending[:boundary + 1]
            if line.startswith(PREFIX):
                message = json.loads(line[len(PREFIX):])
                require(isinstance(message, dict) and PREFIX + canonical(message) == line,
                        "malformed or noncanonical ACM frame")
                return message
            self.noise_bytes += boundary + 1
            self.noise_lines += 1
            require(self.noise_bytes <= NOISE_BYTES and self.noise_lines <= NOISE_LINES,
                    "ACM noise limit exceeded")


def signed_result(fields, code, diagnostic, restore, last_request, key, *, permit=None, proof=None, drain=None):
    require(type(code) is int and -255 <= code <= 255, "invalid native exit status")
    record = {"fields": fields, "code": code, "diagnostic": diagnostic,
              "restore": restore, "last_request": last_request}
    if permit is not None:
        record["permit"] = nonce(permit)
        record["profile"] = proof_profile_digest()
    if proof is not None:
        record["proof"] = validate_proof(proof, fields["boot_id"])
    if drain is not None:
        record["rfkill_drain"] = drain
    return {"kind": "result", "record": record, "signature": sign(canonical(record), key, RESULT_NS)}


def validate_scope(scope):
    require(isinstance(scope, dict) and set(scope) == {"predecessor", "digest"}, "malformed restore scope")
    invocation(scope["predecessor"])
    nonce(scope["digest"])
    return scope


def validate_return_scope(scope):
    require(isinstance(scope, dict) and set(scope) == {"permit", "resume", "profile"}, "malformed return scope")
    nonce(scope["permit"])
    nonce(scope["resume"])
    nonce(scope["profile"])
    return scope


def validate_proof(proof, boot):
    require(isinstance(proof, dict) and set(proof) == {"boot_id", "nonce"} and proof["boot_id"] == boot,
            "USB proof differs from this boot")
    nonce(proof["nonce"])
    return proof


def resume_receipt(fields, restore_path, attempt):
    try:
        raw_receipt = (restore_path.parent / "return-resume.json").read_bytes()
        receipt = json.loads(raw_receipt)
    except (OSError, ValueError):
        return None
    expected = {"boot_id": fields["boot_id"], "invocation": fields["restore"]["predecessor"]}
    if not (attempt == expected and isinstance(receipt, dict) and receipt.get("boot") == fields["boot_id"] and
            receipt.get("outcome") == "pre-rsbm-refusal" and
            receipt.get("phase") in ("after drain", "after root read-only verification") and
            receipt.get("request") == expected["invocation"] and receipt.get("resume") == fields["invocation"] and
            receipt.get("restore") == fields["restore"]["digest"]):
        return None
    return hashlib.sha256(raw_receipt).hexdigest()


def consume_return(store, offer, scope, restore_path):
    with store.lock():
        permit = store.read("return-permit")
        require(permit and permit["boot_id"] == offer["boot_id"] and permit["scope"] == scope and
                scope["profile"] == proof_profile_digest() and now() < permit["expires_ns"] and
                not store.read("return-spent"), "return permit missing, expired or spent")
        require(not os.path.lexists(restore_path), "native root restore record still present")
        raw_receipt = (restore_path.parent / "return-resume.json").read_bytes()
        require(hashlib.sha256(raw_receipt).hexdigest() == permit["receipt"], "native RESUME receipt changed")
        store.write("return-spent", {"scope": scope, "invocation": offer["invocation"]})
        return json.loads(raw_receipt)


def rfkill_drain_summary(restore_path, boot, request_invocation):
    try:
        trace = json.loads((restore_path.parent / "rfkill-drain.json").read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(trace, dict) or trace.get("boot") != boot or trace.get("invocation") != request_invocation:
        return None
    socket = "systemd-rfkill.socket"
    summary = {"socket_listed": socket in trace["listed"], "socket_requested": socket in trace["requested"],
               "stop_returncode": trace.get("returncode")}
    for phase in ("before", "after", "at_refusal"):
        snapshot = dict(line.split("=", 1) for line in trace.get(phase, {}).get(socket, "").splitlines())
        summary[phase] = {field: snapshot[field] for field in
                          ("ActiveState", "ActiveEnterTimestampMonotonic", "InactiveEnterTimestampMonotonic")
                          if field in snapshot}
    return summary


def verify_result(envelope, allowed):
    require(isinstance(envelope, dict) and set(envelope) == {"kind", "record", "signature"} and
            envelope["kind"] == "result", "unexpected ACM result")
    record = envelope["record"]
    keys = {"fields", "code", "diagnostic", "restore", "last_request"}
    require(isinstance(record, dict) and keys <= set(record) <= keys | {"permit", "profile", "proof", "rfkill_drain"}
            and isinstance(record["fields"], dict) and type(record["code"]) is int and -255 <= record["code"] <= 255
            and isinstance(record["diagnostic"], str) and len(record["diagnostic"]) <= 512,
            "malformed ACM result")
    verify(canonical(record), envelope["signature"], allowed, "rango-pixel", RESULT_NS)
    if record["restore"] is not None:
        validate_scope(record["restore"])
    if "permit" in record:
        require(record["code"] == 0 and record["fields"].get("action") == "resume", "unexpected return permit")
        nonce(record["permit"])
        require(record.get("profile") == proof_profile_digest(), "unexpected USB proof profile")
    if "proof" in record:
        require(record["code"] == 0 and record["fields"].get("action") == "return-linux", "unexpected USB proof")
        validate_proof(record["proof"], record["fields"].get("boot_id"))
    return record


def maintenance(channel, store, offer, key, allowed, restore_path, run, start_proof=None):
    try:
        hello = channel.receive(offer["expires_ns"])
        fields = transcript(hello, offer, secrets.token_hex(32))
        end = store.authorize(offer, hello)
        action = fields["action"]
        if action == "resume":
            require(restore_scope(store, offer, restore_path) == fields["restore"], "resume scope differs")
        payload = canonical(fields)
        challenge = {"kind": "challenge", "fields": fields, "signature": sign(payload, key, SERVER_NS)}
        channel.send(challenge)
        proof = channel.receive(end)
        if proof == hello:
            channel.send(challenge)
            proof = channel.receive(end)
        # Consume before validating the first submitted proof, including a bad signature.
        store.authorize(offer, hello, consume=True)
        require(set(proof) == {"kind", "signature"} and proof["kind"] == "proof", "unexpected ACM proof")
        verify(payload, proof["signature"], allowed, "rango-operator", operator_ns(action), store.path)
        require(now() < end, "ACM authorization expired")
        code = 0
        diagnostic = ""
        scope = None
        last_request = None
        permit = None
        receipt_hash = None
        usb_proof = None
        drain = None
        if action == "check":
            scope = restore_scope(store, offer, restore_path)
            with store.lock():
                last_request = store.read("last-request")
                if last_request and last_request["record"]["fields"]["boot_id"] != offer["boot_id"]:
                    last_request = None
                attempted = store.read("request-attempt")
                if attempted and attempted["boot_id"] == offer["boot_id"] and last_request is None:
                    diagnostic = "prior request dispatch has no signed result"
        elif action == "request":
            require(not os.path.lexists(restore_path), "prior maintenance restore record exists")
            with store.lock():
                require(not store.read("request-attempt"), "a request was already dispatched this boot")
                store.write("request-attempt", {"boot_id": offer["boot_id"], "invocation": offer["invocation"]})
            code, diagnostic = run("request")
            if code != 0:
                drain = rfkill_drain_summary(restore_path, offer["boot_id"], offer["invocation"])
            if restore_path.exists():
                data = restore_path.read_bytes()
                require(json.loads(data)["boot"] == offer["boot_id"], "native restore boot differs")
                scope = {"predecessor": offer["invocation"], "digest": hashlib.sha256(data).hexdigest()}
                with store.lock():
                    store.write("restore", {"boot_id": offer["boot_id"], **scope})
        elif action == "resume":
            require(restore_scope(store, offer, restore_path) == fields["restore"], "restore scope changed after proof")
            code, diagnostic = run("resume")
            scope = restore_scope(store, offer, restore_path)
            if scope is None:
                with store.lock():
                    store.delete("restore")
                    if code == 0:
                        receipt_hash = resume_receipt(fields, restore_path, store.read("request-attempt"))
                        if receipt_hash is not None:
                            permit = secrets.token_hex(32)
        else:
            try:
                require(start_proof is not None, "USB proof unavailable")
                receipt = consume_return(store, offer, fields["return"], restore_path)
                usb_proof = start_proof(store, receipt)
                diagnostic = "USB-only SSH proof socket ready"
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                code = 1
                diagnostic = "".join(char for char in str(error) if " " <= char <= "~")[:240]
        result = signed_result(fields, code, diagnostic, scope, last_request, key, permit=permit, proof=usb_proof,
                               drain=drain)
        if permit is not None:
            with store.lock():
                store.write("return-permit", {"boot_id": fields["boot_id"], "receipt": receipt_hash,
                                              "expires_ns": deadline(PERMIT_SECONDS),
                                              "scope": {"permit": permit, "profile": result["record"]["profile"],
                                                        "resume": hashlib.sha256(
                                                  canonical(result["record"])).hexdigest()}})
        if action == "request" or action == "check" and hello["token"] is not None:
            with store.lock():
                if action == "request":
                    store.write("last-request", result)
                else:
                    store.write("check", {"boot_id": offer["boot_id"], "offer": offer["offer"],
                                          "expires_ns": deadline(CHECK_SECONDS)})
        channel.send(result)
    finally:
        store.close(offer)


def respond(channel, action, boot, operator_key, allowed, ticket=None, restore=None, return_scope=None):
    if ticket is not None:
        require(isinstance(ticket, dict) and set(ticket) ==
                {"boot_id", "invocation", "offer", "action", "token", "expires_ns"} and
                ticket["boot_id"] == boot and ticket["action"] == action, "SSH ticket differs from boot or verb")
        nonce(ticket["token"])
    hello = {"kind": "hello", "action": action, "nonce": secrets.token_hex(32),
             "token": ticket["token"] if ticket else None, "restore": restore}
    if action == "return-linux":
        hello["return"] = return_scope
    hello_fields(hello)
    channel.send(hello)
    challenge = channel.receive(deadline(20))
    require(set(challenge) == {"kind", "fields", "signature"} and challenge["kind"] == "challenge" and
            isinstance(challenge["fields"], dict), "unexpected ACM challenge")
    announced = challenge["fields"]
    proof_offer = {"boot_id": boot, "offer": (ticket or announced).get("offer"),
                   "invocation": (ticket or announced).get("invocation")}
    fields = transcript(hello, proof_offer, announced.get("server_nonce"))
    require(announced == fields, "ACM challenge differs from expected transcript")
    payload = canonical(fields)
    verify(payload, challenge["signature"], allowed, "rango-pixel", SERVER_NS)
    channel.send({"kind": "proof", "signature": sign(payload, operator_key, operator_ns(action))})
    result = verify_result(channel.receive(deadline(300)), allowed)
    require(result["fields"] == fields, "ACM result differs from signed challenge")
    if result["last_request"] is not None:
        require(action == "check", "unexpected prior request result")
        previous = verify_result(result["last_request"], allowed)
        require(previous["fields"].get("boot_id") == boot and previous["fields"].get("action") == "request" and
                previous["last_request"] is None, "prior request result differs from this boot")
    return result


def run_native(action):
    # Keep tty stdin and the unit cgroup. Preserve the authenticated child on ACM HUP.
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    managed()
    result = subprocess.run([NATIVE, action], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    output = result.stdout.decode("utf-8", errors="replace")
    diagnostic = "".join(char for char in output if " " <= char <= "~")[-240:]
    return result.returncode, diagnostic


def validate_ncm(links, routes, carrier):
    require(len(links) == 1 and links[0].get("ifname") == USB_DEVICE and
            "UP" in links[0].get("flags", []) and carrier.strip() == "1", "expected live usb0 interface")
    require(any(addr.get("family") == "inet" and addr.get("local") == USB_LOCAL and addr.get("prefixlen") == 24
                for addr in links[0].get("addr_info", [])), "usb0 is missing 172.16.42.1/24")
    require(len(routes) == 1 and routes[0].get("dev") == USB_DEVICE and routes[0].get("dst") == USB_PEER and
            (routes[0].get("from") or routes[0].get("prefsrc")) == USB_LOCAL,
            "peer route must use usb0 and the USB source address")


def verify_proof_units(machine):
    for unit, pin in UNIT_PINS.items():
        path = Path("/usr/lib/systemd/system") / unit
        contents = path.read_bytes()
        require(hashlib.sha256(contents).hexdigest() == pin and
                machine.ctl("cat", unit) == f"# {path}\n{contents.decode().strip()}",
                f"proof unit or override differs: {unit}")
    for unit in (PROOF_SOCKET, PROOF_LEASE):
        require(machine.ctl("show", "-p", "NeedDaemonReload", "--value", unit) == "no",
                f"systemd unit needs reload: {unit}")


def proof_config(path):
    return "\n".join((
        "AddressFamily inet", f"ListenAddress {USB_LOCAL}:22",
        f"HostKey {HOST_KEY}", "AllowUsers root", f"AuthorizedKeysFile {path / 'proof-key'}",
        "AuthenticationMethods publickey", "PubkeyAuthentication yes", "PermitRootLogin prohibit-password",
        "PasswordAuthentication no", "KbdInteractiveAuthentication no", "UsePAM yes",
        "PAMServiceName rango-return-proof",
        "DisableForwarding yes", "PermitTTY no", "PermitUserRC no", "PermitUserEnvironment no",
        "LoginGraceTime 12", "MaxAuthTries 2", "MaxSessions 1",
        f"ForceCommand /usr/bin/python3 {SCRIPT} proof-response", "",
    ))


def proof_profile_digest():
    return hashlib.sha256(canonical(UNIT_PINS) + proof_config(RUNTIME).encode("ascii")).hexdigest()


def verify_proof_profile():
    # ForceCommand still launches the account shell. PAM may activate services.
    # Native firstboot SSH is not an approved proof-only shell/PAM profile.
    raise Rejected("no audited Rango proof-only shell/PAM profile is pinned")


def start_usb_proof(store, receipt):
    machine = managed()["Machine"]()
    require(machine.identity() == receipt["boot"], "USB proof requires the RESUME boot")
    machine.console()
    machine.idle_modem()
    machine.watchdogs_ready()
    machine.quiet_jobs()
    root = machine.root()
    require(root.is_mode("rw") and root.identity == receipt["mount"] and root.flags == receipt["flags"],
            "root writable identity differs from RESUME")
    require(machine.active_units("rango-fastboot-maintenance.target") == ["rango-fastboot-maintenance.target"],
            "USB proof requires maintenance")
    require(not machine.active_units("sshd.service", PROOF_SOCKET, PROOF_LEASE), "SSH listener or proof already active")
    machine.only_console_processes()
    ip = ["/usr/bin/ip", "-j"]
    links = json.loads(subprocess.check_output(ip + ["address", "show", "dev", USB_DEVICE], timeout=3))
    routes = json.loads(subprocess.check_output(ip + ["route", "get", USB_PEER, "from", USB_LOCAL], timeout=3))
    validate_ncm(links, routes, machine.text(f"/sys/class/net/{USB_DEVICE}/carrier"))
    verify_proof_units(machine)
    verify_proof_profile()
    require(not os.path.lexists("/etc/ssh/sshrc"), "system-wide sshrc is outside the fixed SSH proof")
    signer = (store.path / "allowed_signers").read_text().split(maxsplit=1)
    require(len(signer) == 2 and signer[0] == "rango-operator", "missing approved operator key")
    operator = key_line(signer[1])
    require(any(line.split()[:2] == operator.split() for line in ADMIN_KEYS.read_text().splitlines()),
            "SSH proof key is no longer authorized")
    (store.path / "proof-key").write_text(f"restrict {operator}\n")
    config = store.path / "proof-sshd.conf"
    config.write_text(proof_config(store.path))
    subprocess.run(["/usr/bin/sshd", "-t", "-f", config], check=True, capture_output=True, timeout=3)
    proof = {"boot_id": receipt["boot"], "nonce": secrets.token_hex(32)}
    with store.lock():
        store.write("usb-proof", {**proof, "expires_ns": deadline(PROOF_SECONDS)})
    try:
        subprocess.run(["/usr/bin/systemctl", "--no-pager", "start", PROOF_SOCKET],
                       check=True, capture_output=True, timeout=5)
        require(set(machine.active_units(PROOF_SOCKET, PROOF_LEASE)) == {PROOF_SOCKET, PROOF_LEASE},
                "USB proof socket and lease are not both active")
    except (OSError, RuntimeError, subprocess.SubprocessError):
        with store.lock():
            store.delete("usb-proof")
        subprocess.run(["/usr/bin/systemctl", "--no-block", "stop", PROOF_SOCKET, PROOF_LEASE],
                       check=True, capture_output=True, timeout=3)
        raise
    return proof


def fixed_proof(store, boot, connection):
    endpoints = connection.split()
    require(len(endpoints) == 4 and endpoints[0] == USB_PEER and endpoints[2:] == [USB_LOCAL, "22"],
            "SSH proof peer or local endpoint differs")
    with store.lock():
        proof = store.read("usb-proof")
        require(proof and proof["boot_id"] == boot and now() < proof["expires_ns"] and
                not store.read("proof-observed"), "SSH proof missing, expired or already used")
        result = validate_proof({"boot_id": proof["boot_id"], "nonce": proof["nonce"]}, boot)
        store.write("proof-observed", result)
    return result


def proof_response():
    require(os.geteuid() == 0, "fixed SSH proof requires the bound root operator")
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    print(canonical(fixed_proof(Store(RUNTIME), boot, os.environ.get("SSH_CONNECTION", ""))).decode("ascii"))


def serve():
    require(os.geteuid() == 0 and os.ttyname(0) == CONSOLE and os.ttyname(1) == CONSOLE and
            Path("/proc/self/cgroup").read_text().strip() == CGROUP, "wrong tty or systemd cgroup")
    managed()
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    store = Store(RUNTIME)
    with raw(0):
        offer = store.offer(boot, os.environ.get("INVOCATION_ID"), os.getpid(), process_start(os.getpid()))
        try:
            maintenance(Channel(0, 1), store, offer, HOST_KEY, RUNTIME / "allowed_signers", RESTORE, run_native,
                        start_usb_proof)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            with store.lock():
                store.write("last-error", {"boot_id": boot, "invocation": offer["invocation"],
                                           "offer": offer["offer"], "error": str(error)[:240]})
            raise


def fetch_ticket(host, action, identity, known_hosts):
    require(re.fullmatch(r"root@[A-Za-z0-9._:\[\]-]+", host), "expected root@HOST for SSH rendezvous")
    result = subprocess.run(
        ["/usr/bin/ssh", "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", f"UserKnownHostsFile={known_hosts}", "-o", "GlobalKnownHostsFile=/dev/null",
         "-o", "HostKeyAlias=rango-fastboot-rendezvous", "-o", "HostKeyAlgorithms=ssh-ed25519",
         "-o", "UpdateHostKeys=no", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=5", "-i", str(identity),
         "--", host, "/usr/bin/python3", str(SCRIPT), "arm", action],
        capture_output=True, timeout=15)
    if result.returncode:
        detail = " ".join(result.stderr.decode("utf-8", errors="replace").splitlines())
        detail = "".join(char for char in detail if " " <= char <= "~")[-240:]
        raise Rejected(f"SSH arming failed (exit {result.returncode}): {detail or 'no diagnostic'}")
    return json.loads(result.stdout)


def probe_usb_proof(proof, identity, known_hosts):
    result = subprocess.run(
        ["/usr/bin/ssh", "-F", "/dev/null", "-n", "-T", "-b", USB_PEER, "-o", "BatchMode=yes",
         "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known_hosts}",
         "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HostKeyAlias=rango-fastboot-rendezvous",
         "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "UpdateHostKeys=no", "-o", "IdentitiesOnly=yes",
         "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=5", "-i", str(identity),
         "--", f"root@{USB_LOCAL}"],
        capture_output=True, timeout=12)
    require(result.returncode == 0, "USB SSH proof failed; ACM remains available")
    require(json.loads(result.stdout) == proof, "USB SSH proof nonce differs; ACM remains available")


def client(args):
    boot = boot_id(args.boot_id)
    scope = None
    return_scope = None
    if args.action == "resume":
        scope = validate_scope({"predecessor": args.predecessor, "digest": args.restore_digest})
        require(not args.arm_via, "resume uses the ACM restore scope without SSH")
    else:
        require(args.predecessor is None and args.restore_digest is None, "restore options require resume")
        require(args.action != "request" or args.arm_via, "request requires a fresh SSH rendezvous")
    resume_file = getattr(args, "resume_result", None)
    if args.action == "return-linux":
        require(resume_file is not None and not args.arm_via, "return needs a verified RESUME result and no SSH arm")
        resume = json.loads(resume_file.read_bytes())
        require(resume.get("code") == 0 and resume.get("fields", {}).get("action") == "resume" and
                resume["fields"].get("boot_id") == boot, "return needs a successful same-boot RESUME")
        return_scope = validate_return_scope({"permit": resume.get("permit"), "profile": resume.get("profile"),
                                              "resume": hashlib.sha256(canonical(resume)).hexdigest()})
    else:
        require(resume_file is None, "--resume-result requires return-linux")
    with tempfile.TemporaryDirectory(prefix="rango-acm-verify-") as temp:
        pinned = key_line(args.host_pub.read_text())
        allowed = Path(temp) / "allowed_signers"
        allowed.write_text(f"rango-pixel {pinned}\n")
        known_hosts = Path(temp) / "known_hosts"
        known_hosts.write_text(f"rango-fastboot-rendezvous {pinned}\n")
        fd = os.open(args.tty, os.O_RDWR | os.O_NOCTTY | os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            fcntl.ioctl(fd, termios.TIOCEXCL)
            with raw(fd):
                ticket = fetch_ticket(args.arm_via, args.action, args.operator_key, known_hosts) if args.arm_via else None
                result = respond(Channel(fd, fd), args.action, boot, args.operator_key, allowed, ticket, scope,
                                 return_scope)
        finally:
            os.close(fd)
        if args.action == "return-linux" and result["code"] == 0:
            probe_usb_proof(validate_proof(result.get("proof"), boot), args.operator_key, known_hosts)
    print(canonical(result).decode("ascii"))
    return 0 if result["code"] == 0 else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    setup_parser = sub.add_parser("activate")
    setup_parser.add_argument("operator_pub", type=Path)
    setup_parser.add_argument("--enable-request", action="store_true")
    sub.add_parser("serve")
    sub.add_parser("proof-response")
    sub.add_parser("verify-proof-profile")
    arm_parser = sub.add_parser("arm")
    arm_parser.add_argument("action", choices=("check", "request"))
    connect = sub.add_parser("connect")
    connect.add_argument("action", choices=VERBS)
    connect.add_argument("--tty", required=True)
    connect.add_argument("--boot-id", required=True)
    connect.add_argument("--host-pub", required=True, type=Path)
    connect.add_argument("--operator-key", required=True, type=Path)
    connect.add_argument("--arm-via")
    connect.add_argument("--predecessor")
    connect.add_argument("--restore-digest")
    connect.add_argument("--resume-result", type=Path)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        if args.mode == "activate":
            setup(args.operator_pub, args.enable_request)
        elif args.mode == "serve":
            serve()
        elif args.mode == "proof-response":
            proof_response()
        elif args.mode == "verify-proof-profile":
            verify_proof_profile()
        elif args.mode == "arm":
            arm(args.action)
        else:
            return client(args)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"rango-acm-rendezvous: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
