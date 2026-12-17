# SPDX-License-Identifier: MIT
"""Private graph. No ALSA monitor, no host sockets, synthetic input only."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess as sp
import sys
import time
import json

import numpy as np

lab = Path(sys.argv[1])
root = lab.parent.parent
os.chdir(Path.home())
assert os.getenv("PIPEWIRE_RUNTIME_DIR") == str(Path.cwd()) and os.getenv("PIPEWIRE_REMOTE") == "t15"
cfg = Path("config/wireplumber/wireplumber.conf.d")
scripts = Path("share/wireplumber/scripts")
client = Path("tap/pipewire/client.conf.d")
for d in (cfg, scripts, client):
    d.mkdir(parents=True)
policy = (root / "wireplumber.conf").read_text()
for line in ('node.name = "Rango.Playback"', 'media.class = "Audio/Rango"',
             'node.passive = true', 'channelmix.lock-volumes = true', 'resample.disable = true'):
    assert policy.count(line) == 1
(cfg / "90-lab.conf").write_text((lab / "base.conf").read_text() + policy)
(scripts / "tap.lua").write_bytes((lab / "tap.lua").read_bytes())
# Only the observer on the dummy hardware monitor needs private ports.
(client / "99-tap.conf").write_text("context.properties = { wireplumber.daemon = true }")
cat = ["pw-cat", "--raw", "--rate=48000", "--channels=2", "--format=f32", "--latency=480"]
tap = cat + ["-r", "--target", "0", "-P", "{ node.name=Tap media.class=Test/Tap node.passive=true "
             "adapter.auto-port-config={ mode=dsp position=preserve } }", "-"]


@contextmanager
def process(args, **kw):
    p = sp.Popen(args, **kw)
    try:
        yield p
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=3)


def graph(running=False, missing=False):
    items = json.loads(sp.check_output(["pw-dump"], timeout=3))
    nodes = [i["info"] for i in items if i["type"].endswith(":Node")]
    sinks = [i for i in nodes if i["props"].get("media.class") == "Audio/Sink"]
    assert [s["props"]["node.name"] for s in sinks] == ([] if missing else ["Rango.Speaker"])
    if missing:
        return
    assert (sinks[0]["state"] == "running") == running
    assert not any("h1:Freq" in str(p) for p in sinks[0]["params"].get("Props", []))
    passive = [i["info"] for i in items if i["type"].endswith(":Link")
               and i["info"]["props"].get("link.passive")]
    assert len(passive) == (6 if running else 4), passive
    assert all((i["state"] == "active") == running for i in passive)


def impulse():
    z = np.exp(-2j*np.pi*np.fft.rfftfreq(8192))
    w = 2*np.pi*900/48000
    h = ((1+z)/2)**2
    for q in (0.5411961, 1.30656296):
        a = np.sin(w)/(2*q)
        h *= (1+np.cos(w))/2*(1-z)**2 / ((1+a)-2*np.cos(w)*z+(1-a)*z*z)
    return np.fft.irfft(h)[:1024] * (2537 / 32768)


h = impulse()
print("L1 counts", np.abs(h).sum()*32768, flush=True)
x = np.zeros((57600, 2), dtype="<f4")
x[4800, 0], x[5000, 1] = 1, -2
x[8000:9024, 0] = np.sign(h[::-1])
x[8000:9024, 1] = -np.sign(h[::-1])
t = np.arange(28800)/48000
x[13000:41800, 0] = np.sin(2*np.pi*t*(10 + 19990*t/1.2))
x[13000:41800, 1] = np.sin(2*np.pi*t*1000)
x.tofile("in")


def exercise(gain):
    with open("out", "wb") as out, process(tap, stdout=out, env=dict(
            os.environ, XDG_CONFIG_HOME=str(Path("tap").resolve()))):
        time.sleep(.2)
        with open("in", "rb") as f, process(cat + ["-p", "-"], stdin=f) as player:
            time.sleep(.3)
            graph(True)
            # The dummy ALSA sink contributes zero hardware latency.
            # Check propagation through the loopback all the way to the client.
            nodes = json.loads(sp.check_output(["pw-dump"],env=dict(
                os.environ, XDG_CONFIG_HOME=str(Path("tap").resolve()))))
            for name in ("Rango.Bound", "Rango.Speaker", "pw-cat"):
                info, = (i["info"] for i in nodes if i["type"].endswith(":Node") and
                         i["info"]["props"].get("node.name") == name)
                latency, = (l for l in info["params"]["Latency"] if l["direction"] == "Input")
                assert latency["minRate"] == latency["maxRate"] == 2304, latency
            for ch in ("FL", "FR"):
                port, = (i["info"] for i in nodes if i["type"].endswith(":Port") and
                         i["info"]["props"].get("port.alias") == "pw-cat:output_"+ch)
                latency, = (l for l in port["params"]["Latency"] if l["direction"] == "Input")
                assert latency["minRate"] == latency["maxRate"] == 2304, latency
            print("LATENCY=2304 frames", flush=True)
            assert player.wait(timeout=4) == 0
        time.sleep(.15)
    y = np.fromfile("out", dtype="<f4").reshape(-1, 2)
    start = np.flatnonzero(abs(y[:, 0]) > 1e-5)[0] - 4800
    # The session may have processed silence before the first graph cycle.
    # Try whole preceding quanta of silence without changing the source.
    errors = []
    for pad in range(0,1152,128):
        raw = bytes(pad*8)+(x*gain).tobytes()
        ref = np.frombuffer(sp.check_output([os.environ["RENDER"]], input=raw), "<f4").reshape(-1, 2)[2304+pad:]
        errors.append(np.max(abs(y[start:start+44000] - ref[:44000])) * 32768)
        if errors[-1] < 1:
            break
    err = min(errors)
    print("gain", gain, "frames", len(y), "error counts", err, "peak", np.max(abs(y))*32768)
    assert 0 <= start and err < 1 and np.max(abs(y))*32768 <= 6129
    time.sleep(.2)
    graph()


def alive(p):
    time.sleep(.45)
    assert p.poll() is None


with process(["pipewire", "-c", str(lab / "lab.conf")]) as daemon:
    time.sleep(.2)
    with process(["wireplumber"]) as missing:
        alive(missing)
        graph(missing=True)
    (scripts / "rango-speaker.lua").write_bytes((root / "rango-speaker.lua").read_bytes())
    for attempt in range(2):
        with process(["wireplumber"]) as wp:
            alive(wp)
            graph()
            sp.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1"], check=True)
            exercise(1)
            sp.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.5"], check=True)
            exercise(.125)
            sp.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1"], check=True)
            with open("in", "rb") as f, process(cat + ["-p", "-"], stdin=f) as player:
                time.sleep(.4)
                assert player.poll() is None
                wp.kill()
                wp.wait(timeout=2)
                time.sleep(.1)
                graph(missing=True)
    assert daemon.poll() is None
print("SPEAKER=PASS")
