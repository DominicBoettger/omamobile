#!/usr/bin/env python3
"""Replay the actual packaged profile scripts against a fake Rango filesystem."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

stage = Path(__file__).resolve().parent
profile_name = "/usr/lib/omamobile/rango-powervr-session"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    profile = root / profile_name[1:]
    shutil.copytree(stage / "payload", profile)
    for name in ("start", "preflight", "run-session", "run-gpu"):
        path = profile / name
        shebang, body = path.read_text().split("\n", 1)
        for prefix in ("/usr/", "/sys/", "/dev/"):
            body = body.replace(prefix, str(root) + prefix)
        path.write_text(shebang + "\n" + body)

    def fixture(path, content):
        path = root / path.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    host_pins = profile / "HOST-SHA256SUMS"
    files = []
    for line in host_pins.read_text().splitlines():
        _, name = line.split()
        artifact = fixture(name, name)
        files.append(f"{digest(artifact)}  {artifact}")
    host_pins.write_text("\n".join(files) + "\n")
    def seal():
        (profile / "SHA256SUMS").write_text(
            "".join(f"{digest(p)}  {p.relative_to(profile)}\n"
                    for p in sorted(profile.rglob("*")) if p.is_file() and p.name != "SHA256SUMS"))

    # The real gpu-check runs once below; elsewhere a stand-in answers for
    # the driver: it accepts the found render node unless told to refuse.
    real_check = (profile / "gpu-check").read_bytes()
    refuse = root / "gpu-check-refuses"

    def stand_in_check():
        path = profile / "gpu-check"
        path.write_text(f"#!/usr/bin/bash\n[[ $1 == {root}/dev/dri/renderD128 ]] || {{ echo \"node $1\"; exit 1; }}\n"
                        f"[[ -f {refuse} ]] && {{ cat {refuse}; exit 1; }}\nexit 0\n")
        path.chmod(0o755)
        seal()

    stand_in_check()

    for name, value in {
        "laguna_color_render": "Y", "laguna_test_d24s8": "Y",
        "laguna_demand_khz": "1094000", "laguna_demand_hold_ms": "36",
    }.items():
        fixture(f"sys/module/powervr/parameters/{name}", value)

    for node in ("card0", "renderD128"):
        parent = root / "dev/dri"
        parent.mkdir(parents=True, exist_ok=True)
        (parent / node).symlink_to("/dev/null")
        node_dir = root / "sys/class/drm" / node / "device"
        node_dir.mkdir(parents=True)
        target = root / ("dc9x00" if node == "card0" else "powervr")
        target.mkdir()
        (node_dir / "driver").symlink_to(target)
    for panel in ("DSI-1", "DSI-2"):
        (root / "sys/class/drm" / f"card0-{panel}").mkdir()
    (root / "usr/lib/libaquamarine.so.15").symlink_to("libaquamarine.so.0.16.0")
    (root / "usr/lib/dri/zink_dri.so").symlink_to("libdril_dri.so")

    invocation = ("#!/usr/bin/python3\nimport json, os, sys\n"
                  "print(json.dumps({'args': sys.argv[1:], 'env': dict(os.environ)}))\n")
    for bin_name in ("uwsm", "start-hyprland"):
        fixture("usr/bin/" + bin_name, invocation).chmod(0o755)
    dev = profile / "preflight"
    assert subprocess.check_output([dev], text=True).strip() == str(root / "dev/dri/card0")

    start = json.loads(subprocess.check_output([profile / "start"], text=True))
    assert start["args"] == ["start", "-g", "-1", "-e", "-D", "Hyprland", "--", str(profile / "run-session")]
    # The outer SDDM launcher leaves the activation environment untouched.
    assert start["env"].get("GALLIUM_DRIVER") == os.environ.get("GALLIUM_DRIVER")
    env = dict(os.environ, LIBGL_ALWAYS_SOFTWARE="1", GBM_ALWAYS_SOFTWARE="1",
               QT_QUICK_BACKEND="software", AQ_DEFER_PRIMARY_RENDERER="1",
               MESA_LOADER_DRIVER_OVERRIDE="kms_swrast")
    call = json.loads(subprocess.check_output([profile / "run-session", "--fixture"], text=True, env=env))
    assert call["args"] == ["--path", str(profile / "run-gpu"), "--", "--fixture"]
    assert call["env"]["GALLIUM_DRIVER"] == "zink"
    assert call["env"]["OMARCHY_SHELL_ENV_DIR"] == str(profile / "shell-env")
    assert call["env"]["QSG_RHI_BACKEND"] == "vulkan"
    assert all(key not in call["env"] for key in
               ("LIBGL_ALWAYS_SOFTWARE", "GBM_ALWAYS_SOFTWARE", "QT_QUICK_BACKEND", "AQ_DEFER_PRIMARY_RENDERER"))
    fixture("sys/module/powervr/parameters/laguna_demand_khz", "806000")
    fail = subprocess.run([profile / "start"], capture_output=True, text=True)
    assert fail.returncode == 1 and not fail.stdout and "Select Omarchy" in fail.stderr
    fixture("sys/module/powervr/parameters/laguna_demand_khz", "1094000")

    def refused(reason):
        fail = subprocess.run([profile / "start"], capture_output=True, text=True)
        assert fail.returncode == 1 and not fail.stdout and reason in fail.stderr, fail.stderr
        assert "Select Omarchy" in fail.stderr

    # Any module build passes that the driver check accepts: no build pins.
    for name in ("sys/kernel/notes", "sys/module/powervr/notes/.note.gnu.build-id",
                 "sys/module/clk_lga_gpu_pf_state/notes/.note.gnu.build-id"):
        fixture(name, "another build")
    assert subprocess.check_output([dev], text=True).strip() == str(root / "dev/dri/card0")
    # The driver check's reason reaches the fallback message.
    refuse.write_text("the GPU driver does not report the Laguna quirk LGA1 (geometry shared registers)\n")
    refused("Omarchy PowerVR: the GPU driver does not report the Laguna quirk LGA1")
    refuse.unlink()
    # The real gpu-check: a render node that is not a powervr device
    # (here /dev/null) does not answer the queries and falls back.
    (profile / "gpu-check").write_bytes(real_check)
    seal()
    refused("the render node does not answer the powervr queries")
    stand_in_check()
    # The desktop libraries stay pinned.
    fixture("usr/lib/libaquamarine.so.0.16.0", "changed library")
    refused("a desktop library differs from the canary pin")

print("PASS SDDM/UWSM argv, stock watchdog, Vulkan shell scope, GPU role checks, functional GPU driver check and fail-closed pins")
