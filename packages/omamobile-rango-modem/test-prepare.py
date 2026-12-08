#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Tests for payload/prepare against a mocked kernel and hardware.

Each case builds a fake root (sysfs, device tree, markers, modules), puts
fake insmod, modinfo, systemctl and pgrep first in PATH and runs prepare in
a child process with its pinned digests replaced by those of the fake
files. Run: python3 -B test-prepare.py
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap

HERE = Path(__file__).resolve().parent
PREPARE = HERE / "payload" / "prepare"
BOOT = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"
INV = "0123456789abcdef0123456789abcdef"
RELEASE = "7.3.0-rc6-omamobile-push1-rango-pcieclass-fdba4580451c-u1-d120"
VERMAGIC = f"{RELEASE} SMP preempt mod_unload aarch64"
ORDER = ["s5910.ko", "cp-pmic.ko", "spmi-bitbang.ko", "rango-spmi-overlay.ko", "shm_ipc.ko",
         "rango-cpif-memory.ko", "pcie-gs201-cp.ko allow_hw=1", "cpif.ko",
         "rango-cpif-interface.ko", "rango-pcie-provider.ko"]
BASE_PATHS = {
    "s5910": "drivers/soc/google/s5910.ko",
    "cp-pmic": "drivers/soc/google/cp-pmic.ko",
    "spmi-bitbang": "drivers/spmi/spmi-bitbang.ko",
    "shm_ipc": "drivers/soc/google/cpif/shm_ipc.ko",
    "pcie-gs201-cp": "drivers/pci/controller/dwc/pcie-gs201-cp.ko",
}
OWN = ["cpif", "voice/cpif", "voice/modem_notifier", "voice/snd-soc-lga-aoc", "rango-spmi-overlay", "rango-cpif-memory", "rango-cpif-interface", "rango-pcie-provider"]

FAKE_INSMOD = r'''#!/usr/bin/python3
import os, sys, time
from pathlib import Path
T = Path(os.environ["OMAMOBILE_RANGO_MODEM_TEST_ROOT"])
name = Path(sys.argv[1]).name
tag = ("voice/" if Path(sys.argv[1]).parent.name == "voice" else "") + name
with open(T / "insmod.log", "a") as f:
    f.write(" ".join([tag, *sys.argv[2:]]) + "\n")
if os.environ.get("FAKE_FAIL") == name:
    sys.exit(1)
if os.environ.get("FAKE_HANG") == name:
    time.sleep(30)
def mod(n):
    (T / "sys/module" / n).mkdir(parents=True)
def bind(dev, drv, base="sys/bus/platform/devices"):
    d = T / base / dev
    d.mkdir(parents=True, exist_ok=True)
    (d / "driver").symlink_to(f"../../../bus/platform/drivers/{drv}")
DT = T / "sys/firmware/devicetree/base"
if name == "s5910.ko": mod("s5910")
elif name == "cp-pmic.ko": mod("cp_pmic")
elif name == "spmi-bitbang.ko": mod("spmi_bitbang")
elif name == "rango-spmi-overlay.ko":
    bind("spmi-bitbang", "spmi-bitbang")
    bind("spmi-0-00", "cp-pmic-spmi", "sys/bus/spmi/devices")
    bind("spmi-0-05", "s5910-spmi", "sys/bus/spmi/devices")
elif name == "shm_ipc.ko": mod("shm_ipc")
elif name == "rango-cpif-memory.ko": bind("cp-shmem", "cp_shmem")
elif name == "pcie-gs201-cp.ko":
    (T / "sys/module/pcie_gs201_cp/parameters").mkdir(parents=True)
    (T / "sys/module/pcie_gs201_cp/parameters/allow_hw").write_text("Y\n")
elif name == "cpif.ko": mod("cpif")
elif name == "rango-cpif-interface.ko":
    bind("cpif", "cp_interface")
    (T / "sys/bus/platform/devices/cpif/modem_state").write_text("OFFLINE\n")
    for n in ("umts_boot0", "umts_rfs0"):
        (T / "dev" / n).write_text("")
elif name == "rango-pcie-provider.ko":
    (DT / "soc/pcie@c500000/status").write_bytes(b"okay\0")
    bind("c500000.pcie", "google-lga-pcie")
'''

FAKES = {
    "insmod": FAKE_INSMOD,
    "modinfo": f'#!/bin/sh\necho "${{FAKE_VERMAGIC:-{VERMAGIC}}}"\n',
    "systemctl": textwrap.dedent('''\
        #!/bin/sh
        case $1 in
        show) echo "InvocationID=${FAKE_UNIT_INV}"; echo "ActiveState=${FAKE_UNIT_STATE:-activating}" ;;
        is-enabled) echo "${FAKE_ENABLED:-disabled}" ;;
        esac
        '''),
    "pgrep": '#!/bin/sh\n[ "$2" = "$FAKE_RUNNING" ] && exit 0\nexit 1\n',
}

RUNNER = textwrap.dedent('''\
    import json, os, sys
    from importlib.machinery import SourceFileLoader
    m = SourceFileLoader("prepare", sys.argv[1]).load_module()
    pins = json.loads(os.environ["PINS"])
    m.KERNEL_NOTES = pins["notes"]
    m.OWN = pins["own"]
    m.BASE = {k: (m.BASE[k][0], v) for k, v in pins["base"].items()}
    sys.exit(m.main())
    ''')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_root(tmp):
    t = Path(tmp) / "root"
    w = lambda rel, data: (t / rel).parent.mkdir(parents=True, exist_ok=True) or (t / rel).write_bytes(data)
    w("sys/kernel/notes", b"notes")
    w("proc/1/comm", b"systemd\n")
    w("proc/bootconfig", b'androidboot.slot_suffix = "_b"\n')
    w("proc/sys/kernel/random/boot_id", (BOOT + "\n").encode())
    w("var/lib/omamobile/root-boot-ready", (BOOT + "\n").encode())
    dt = "sys/firmware/devicetree/base/"
    w(dt + "__symbols__/s5910_bb", b"/spmi-bitbang\0")
    w(dt + "__symbols__/pcie0", b"/soc/pcie@c500000\0")
    for node in ("spmi-bitbang", "cpif", "cp-shmem", "soc/pcie@c500000"):
        w(dt + node + "/status", b"disabled\0")
    w("dev/watchdog0", b"")
    (t / "run").mkdir()
    (t / "sys/module").mkdir(parents=True)
    pins = {"notes": sha(b"notes"), "own": {}, "base": {}}
    for name in OWN:
        data = f"own {name}".encode()
        w(f"usr/lib/omamobile/rango-modem/modules/{name}.ko", data)
        pins["own"][name] = sha(data)
    for name, rel in BASE_PATHS.items():
        data = f"base {name}".encode()
        w(f"usr/lib/modules/{RELEASE}/kernel/{rel}", data)
        pins["base"][name] = sha(data)
    bindir = Path(tmp) / "bin"
    bindir.mkdir()
    for name, body in FAKES.items():
        (bindir / name).write_text(body)
        (bindir / name).chmod(0o755)
    (Path(tmp) / "runner.py").write_text(RUNNER)
    return t, bindir, pins


def run(tmp, t, bindir, pins, **env):
    e = dict(os.environ, OMAMOBILE_RANGO_MODEM_TEST_ROOT=str(t), PATH=f"{bindir}:{os.environ['PATH']}",
             INVOCATION_ID=INV, FAKE_UNIT_INV=INV, PINS=json.dumps(pins))
    e.update(env)
    r = subprocess.run([sys.executable, "-B", str(Path(tmp) / "runner.py"), str(PREPARE)],
                       capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL, timeout=60)
    return r.returncode, r.stdout


def loaded(t):
    log = t / "insmod.log"
    return log.read_text().splitlines() if log.exists() else []


FAILS = 0


def check(name, cond, detail=""):
    global FAILS
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f": {detail}"))
    FAILS += not cond


def case(name, setup=None, pins_change=None, **env):
    tmp = tempfile.mkdtemp(prefix="rango-modem-prepare-")
    t, bindir, pins = make_root(tmp)
    if setup:
        setup(t)
    if pins_change:
        pins_change(pins)
    rc, out = run(tmp, t, bindir, pins, **env)
    return t, rc, out, (tmp, bindir, pins)


def voice_on(t):
    (t / "etc/omamobile").mkdir(parents=True, exist_ok=True)
    (t / f"etc/omamobile/rango-modem-voice-enable.consumed-{BOOT}").write_text("")
    (t / "sys/module/modem_notifier").mkdir(parents=True)
    (t / "sys/module/snd_soc_lga_aoc/parameters").mkdir(parents=True)
    (t / "sys/module/snd_soc_lga_aoc/parameters/ap_voice").write_text("Y\n")


def main():
    t, rc, out, ctx = case("good")
    check("good: VOICE=off without the switch", "VOICE=off" in out.splitlines(), out)
    check("good: exit 0 and RESULT=PASS", rc == 0 and out.splitlines()[-1] == "RESULT=PASS prepared", out)
    check("good: tested load order", loaded(t) == ORDER, loaded(t))
    for line in ("GATES=PASS", "SPMI=PASS", "CPIF=OFFLINE", "PROVIDER=PASS CPIF=OFFLINE"):
        check(f"good: prints {line}", line in out.splitlines(), out)
    check("good: cpif blocked for this boot",
          (t / "run/modprobe.d/91-rango-modem-prepare.conf").read_text() == "blacklist cpif\ninstall cpif /usr/bin/false\n")
    check("good: watchdog fed and disarmed", (t / "dev/watchdog0").read_bytes().endswith(b"KV"))
    check("good: attempt recorded", (t / "run/omamobile-rango-modem/attempt").read_text() == BOOT + "\n")
    rc2, out2 = run(ctx[0], t, ctx[1], ctx[2])
    check("second start in the boot refused, nothing loaded",
          rc2 == 1 and "already attempted" in out2 and loaded(t) == ORDER, out2)

    def refused(name, out, rc, t):
        check(f"{name}: refused before any load", rc == 1 and "RESULT=FAIL" in out and not loaded(t)
              and not (t / "run/modprobe.d").exists(), out)

    t, rc, out, _ = case("voice", setup=voice_on)
    check("voice: exit 0, VOICE=on", rc == 0 and "VOICE=on" in out.splitlines()
          and out.splitlines()[-1] == "RESULT=PASS prepared", out)
    check("voice: the call-audio cpif in the tested order",
          loaded(t) == [("voice/cpif.ko" if x == "cpif.ko" else x) for x in ORDER], loaded(t))
    t, rc, out, _ = case("armed, not consumed", setup=lambda t: (voice_on(t), (t / f"etc/omamobile/rango-modem-voice-enable.consumed-{BOOT}").rename(
                             t / "etc/omamobile/rango-modem-voice-enable")))
    check("an armed switch not consumed at boot: plain cpif", rc == 0 and "VOICE=off" in out.splitlines() and loaded(t) == ORDER, out)
    t, rc, out, _ = case("voice off with the voice driver loaded",
                         setup=lambda t: (voice_on(t), (t / f"etc/omamobile/rango-modem-voice-enable.consumed-{BOOT}").rename(
                             t / "etc/omamobile/rango-modem-voice-enable.consumed-0f1e2d3c-0000-0000-0000-000000000000")))
    check("consumed in another boot only: plain cpif", rc == 0 and loaded(t) == ORDER, loaded(t))

    def voice_without(path):
        return lambda t: (voice_on(t), (t / path).rmdir() if (t / path).is_dir() else (t / path).unlink())

    for label, kwargs in [
        ("voice: modem notifier not loaded", dict(setup=voice_without("sys/module/modem_notifier"))),
        ("voice: tree AoC driver loaded", dict(setup=voice_without("sys/module/snd_soc_lga_aoc/parameters/ap_voice"))),
        ("voice: AoC without ap_voice", dict(setup=lambda t: (voice_on(t), (t / "sys/module/snd_soc_lga_aoc/parameters/ap_voice").write_text("N\n")))),
        ("voice: switch is a symlink", dict(setup=lambda t: (voice_on(t), (t / f"etc/omamobile/rango-modem-voice-enable.consumed-{BOOT}").unlink(),
                                                              (t / f"etc/omamobile/rango-modem-voice-enable.consumed-{BOOT}").symlink_to("/dev/null"),
                                                              (t / "sys/module/modem_notifier").rmdir()))),
    ]:
        t, rc, out, _ = case(label, **kwargs)
        if label == "voice: switch is a symlink":
            check("a symlinked consumed switch counts as off", rc == 0 and "VOICE=off" in out.splitlines() and loaded(t) == ORDER, out)
        else:
            refused(label, out, rc, t)

    for label, kwargs in [
        ("wrong own module bytes", dict(pins_change=lambda p: p["own"].update(cpif="0" * 64))),
        ("wrong base module bytes", dict(pins_change=lambda p: p["base"].update(shm_ipc="0" * 64))),
        ("wrong kernel notes", dict(pins_change=lambda p: p.update(notes="0" * 64))),
        ("wrong vermagic", dict(FAKE_VERMAGIC="6.0 SMP")),
        ("not under the unit", dict(INVOCATION_ID="")),
        ("unit not activating", dict(FAKE_UNIT_STATE="active")),
        ("unit enabled", dict(FAKE_ENABLED="enabled")),
        ("rfsd running", dict(FAKE_RUNNING="rfsd")),
        ("bring-up latch present", dict(setup=lambda t: (t / "var/lib/omamobile/modem-bringup-started").write_text("x"))),
        ("NV overlay enabled", dict(setup=lambda t: ((t / "etc/omamobile").mkdir(parents=True),
                                                     (t / "etc/omamobile/modem-nv-overlay-enable").write_text("")))),
        ("GPU prepared in this boot", dict(setup=lambda t: (t / "run/rango-gpu-prep").mkdir())),
        ("boot not confirmed", dict(setup=lambda t: (t / "var/lib/omamobile/root-boot-ready").write_text("other\n"))),
        ("boot pending", dict(setup=lambda t: (t / "var/lib/omamobile/root-boot-pending").write_text(BOOT))),
        ("slot A", dict(setup=lambda t: (t / "proc/bootconfig").write_text('androidboot.slot_suffix = "_a"\n'))),
        ("wrong voice AoC module bytes", dict(pins_change=lambda p: p["own"].update({"voice/snd-soc-lga-aoc": "0" * 64}))),
        ("cpif already loaded", dict(setup=lambda t: (t / "sys/module/cpif").mkdir())),
        ("PCIe already enabled", dict(setup=lambda t: (t / "sys/firmware/devicetree/base/soc/pcie@c500000/status").write_bytes(b"okay\0"))),
    ]:
        t, rc, out, _ = case(label, **kwargs)
        refused(label, out, rc, t)

    t, rc, out, _ = case("cpif load fails", FAKE_FAIL="cpif.ko")
    check("insmod failure stops the sequence", rc == 1 and loaded(t) == ORDER[:8]
          and out.splitlines()[-1] == "RESULT=FAIL insmod cpif.ko exit 1"
          and (t / "dev/watchdog0").read_bytes().endswith(b"V"), (loaded(t), out))

    t, rc, out, _ = case("provider stalls", FAKE_HANG="rango-pcie-provider.ko")
    check("a stalled insmod leaves the watchdog armed", rc == 1 and "LOAD_STALL leaving the watchdog armed" in out
          and not (t / "dev/watchdog0").read_bytes().endswith(b"V"), out)

    print("ALL_TESTS_PASS" if not FAILS else f"TESTS_FAILED={FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
