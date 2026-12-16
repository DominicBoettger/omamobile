#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for omamobile-rango-autologin. Run: python3 -B test-autologin.py"""
import contextlib
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
LIB = "/usr/lib/omamobile/rango-autologin"


def load_witness():
    spec = importlib.util.spec_from_file_location("witness", HERE / "startup-display-witness.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


W = load_witness()


def samples(te_steps, enabled=(True, False), start=0.0, step=0.5, pid=100, ticks=7):
    te = [0, 0]
    out = []
    for i, (inner, outer) in enumerate(te_steps):
        te = [te[0] + inner, te[1] + outer]
        out.append(W.Sample(start + i * step, pid, ticks, enabled, tuple(te)))
    return out


class Witness(unittest.TestCase):
    def test_empty_or_dark_is_inconclusive(self):
        self.assertEqual(W.classify([]), "inconclusive")
        self.assertEqual(W.classify(samples([(30, 0)] * 5, enabled=(False, False))), "inconclusive")

    def test_counting_panel_is_advancing(self):
        self.assertEqual(W.classify(samples([(30, 0)] * 5)), "advancing")

    def test_three_intervals_are_not_enough(self):
        self.assertEqual(W.classify(samples([(30, 0)] * 3)), "inconclusive")

    def test_frozen_counter_for_eight_seconds_is_stalled(self):
        self.assertEqual(W.classify(samples([(0, 0)] * 18)), "stalled")
        self.assertEqual(W.classify(samples([(0, 0)] * 10)), "inconclusive")

    def test_counter_going_back_is_inconclusive(self):
        series = samples([(30, 0)] * 5)
        last = series[-1]
        series.append(W.Sample(last.when + 0.5, last.pid, last.start_ticks, last.enabled, (1, 0)))
        self.assertEqual(W.classify(series), "inconclusive")

    def test_new_compositor_restarts_the_window(self):
        old = samples([(0, 0)] * 18)
        new = samples([(30, 0)] * 2, start=old[-1].when + 0.5, pid=200)
        self.assertEqual(W.classify(old + new), "inconclusive")

    def test_gap_restarts_the_window(self):
        early = samples([(0, 0)] * 10)
        late = samples([(0, 0)] * 10, start=early[-1].when + 2.0)
        late = [W.Sample(s.when, s.pid, s.start_ticks, s.enabled, early[-1].te) for s in late]
        self.assertEqual(W.classify(early + late), "inconclusive")


def drm_tree(base, layout, nodes=True):
    """Build a sysfs/devfs stand-in: layout = [(card index, driver, connectors)]."""
    drm, dev, drivers = base / "class/drm", base / "dev/dri", base / "bus/platform/drivers"
    for path in (drm, dev, drivers):
        path.mkdir(parents=True, exist_ok=True)
    for index, driver, connectors in layout:
        device = base / "devices" / f"{driver}-{index}"
        device.mkdir(parents=True)
        (drivers / driver).mkdir(exist_ok=True)
        (device / "driver").symlink_to(drivers / driver)
        (drivers / driver / device.name).symlink_to(device)
        if not (drivers / driver / "module").is_symlink():
            (drivers / driver / "module").symlink_to(base / "devices")
        name = f"card{index}" if driver != "powervr" else f"renderD{128 + index}"
        node = drm / name
        node.mkdir()
        (node / "device").symlink_to(device)
        if nodes:
            (dev / name).symlink_to("/dev/null")  # a character device
        for n in range(1, connectors + 1):
            connector = drm / f"{name}-DSI-{n}"
            connector.mkdir()
            (connector / "dpms").write_text(("Off", "On")[n - 1])
        (device / "te_counts").write_text("0 0")
    return drm, dev, drivers


class Devices(unittest.TestCase):
    """The launcher's bounded wait counts the devices the preflight needs."""
    text = (HERE / "omarchy-rango-auto").read_text()

    def count(self, layout, nodes=True):
        function = re.search(r"^drm_devices\(\) \{\n.*?^\}\n", self.text, re.M | re.S).group(0)
        with tempfile.TemporaryDirectory() as tmp:
            drm, dev, _ = drm_tree(Path(tmp), layout, nodes)
            function = function.replace("local drm=/sys/class/drm dev=/dev/dri",
                                        f"local drm={drm} dev={dev}")
            out = subprocess.run(["bash", "-euo", "pipefail", "-c",
                                  function + 'drm_devices; printf "%s %s" "$kms" "$render"'],
                                 capture_output=True, text=True, check=True).stdout
        return tuple(map(int, out.split()))

    def test_display_first(self):
        self.assertEqual(self.count([(0, "dc9x00", 2), (0, "powervr", 0)]), (1, 1))

    def test_display_bound_after_the_gpu(self):
        self.assertEqual(self.count([(0, "panfrost", 0), (1, "dc9x00", 2), (0, "powervr", 0)]), (1, 1))

    def test_display_not_bound_yet(self):
        self.assertEqual(self.count([(0, "powervr", 0)]), (0, 1))

    def test_gpu_not_bound_yet(self):
        self.assertEqual(self.count([(0, "dc9x00", 2)]), (1, 0))

    def test_one_connector_is_not_the_panel_pair(self):
        self.assertEqual(self.count([(0, "dc9x00", 1), (0, "powervr", 0)]), (0, 1))

    def test_other_driver_with_two_connectors(self):
        self.assertEqual(self.count([(0, "simpledrm", 2), (0, "powervr", 0)]), (0, 1))

    def test_two_display_cards(self):
        self.assertEqual(self.count([(0, "dc9x00", 2), (1, "dc9x00", 2), (0, "powervr", 0)]), (2, 1))

    def test_missing_device_nodes(self):
        self.assertEqual(self.count([(0, "dc9x00", 2), (0, "powervr", 0)], nodes=False), (0, 0))

    def wait(self, layout, appear_after=None, bound=None):
        """Run the wait block; the panel card appears after N sleeps."""
        block = re.search(r"^drm_devices\(\) \{\n.*?^done\n", self.text, re.M | re.S).group(0)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            drm, dev, _ = drm_tree(base / "now", layout)
            late = base / "late"
            block = block.replace("local drm=/sys/class/drm dev=/dev/dri",
                                  f"local drm={drm} dev={dev}")
            if appear_after is not None:
                drm_tree(late, [(1, "dc9x00", 2)])
                hook = (f'sleep() {{ slept=$((slept + 1)); if (( slept == {appear_after} )); then '
                        f'cp -a {late}/devices/. {base}/now/devices/; '
                        f'cp -a {late}/class/drm/. {drm}/; cp -a {late}/dev/dri/. {dev}/; fi; }}\n')
            else:
                hook = "sleep() { slept=$((slept + 1)); }\n"
            if bound is not None:
                block = block.replace("try >= 150", f"try >= {bound}")
            out = subprocess.run(["bash", "-euo", "pipefail", "-c", "slept=0\n" + hook + block +
                                  'echo "SLEPT=$slept"'],
                                 capture_output=True, text=True, check=True).stdout
        return out

    def test_ready_at_once(self):
        out = self.wait([(0, "dc9x00", 2), (0, "powervr", 0)])
        self.assertRegex(out, r"^RANGO_DRM_READY waited_ms=\d+\nSLEPT=0\n$")

    def test_display_appears_late(self):
        out = self.wait([(0, "powervr", 0)], appear_after=3)
        self.assertRegex(out, r"^RANGO_DRM_READY waited_ms=\d+\nSLEPT=3\n$")

    def test_two_cards_end_the_wait_at_once(self):
        out = self.wait([(0, "dc9x00", 2), (1, "dc9x00", 2), (0, "powervr", 0)])
        self.assertRegex(out, r"^RANGO_DRM_WAIT_END waited_ms=\d+ kms=2 render=1\nSLEPT=0\n$")

    def test_timeout_names_what_is_missing(self):
        out = self.wait([(0, "powervr", 0)], bound=4)
        self.assertRegex(out, r"^RANGO_DRM_WAIT_END waited_ms=\d+ kms=0 render=1\nSLEPT=4\n$")

    def test_wait_is_bounded_and_logged(self):
        self.assertIn("try >= 150", self.text)
        self.assertIn("sleep .2", self.text)
        self.assertIn("kms > 1 || try >= 150", self.text)
        self.assertIn("RANGO_DRM_READY waited_ms=", self.text)
        self.assertIn("RANGO_DRM_WAIT_END waited_ms=", self.text)
        self.assertLess(self.text.index("RANGO_DRM_WAIT_END"),
                        self.text.index('"$profile/preflight"'))

    def test_new_markers_stay_outside_the_launcher_decision_prefix(self):
        # Device gates count the RANGO_AUTO_ lines of a running session and
        # require exactly one (the launcher decision); the wait must not add one.
        block = re.search(r"^drm_devices\(\) \{\n.*?^done\n", self.text, re.M | re.S).group(0)
        self.assertNotIn("RANGO_AUTO_", block)
        self.assertIn("RANGO_DRM_READY waited_ms=", block)
        self.assertIn("RANGO_DRM_WAIT_END waited_ms=", block)

    def test_wait_uses_the_boot_clock(self):
        self.assertIn("</proc/uptime", self.text)
        self.assertNotIn("EPOCHREALTIME", self.text)


class WitnessCard(unittest.TestCase):
    """The witness finds the panel's card by the device bound to dc9x00."""

    def observe(self, layout, appear_at=None):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            clock = {"t": 0.0}
            counters = []

            def populate():
                drm, _, _ = drm_tree(base, layout)
                counters.extend(p for p in (base / "devices").glob("*/te_counts"))

            def sleep(dt):
                clock["t"] += dt
                if appear_at is not None and clock["t"] == appear_at:
                    populate()
                for path in counters:
                    path.write_text(f"0 {int(clock['t'] * 60)}")

            if appear_at is None:
                populate()
            else:
                for path in (base / "class/drm", base / "bus/platform/drivers/dc9x00"):
                    path.mkdir(parents=True)
            module = load_witness()
            module.DRM = base / "class/drm"
            module.DRIVER = base / "bus/platform/drivers/dc9x00"
            module.compositor = lambda: (100, 42)
            module.time = type("Clock", (), {"monotonic": staticmethod(lambda: clock["t"]),
                                             "sleep": staticmethod(sleep)})
            with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
                return module.observe(20)

    def test_card0(self):
        self.assertEqual(self.observe([(0, "dc9x00", 2)]), ("advancing", 0))

    def test_card1_after_another_card(self):
        self.assertEqual(self.observe([(0, "panfrost", 0), (1, "dc9x00", 2)]), ("advancing", 0))

    def test_card10_appears_late(self):
        self.assertEqual(self.observe([(10, "dc9x00", 2)], appear_at=10), ("advancing", 0))

    def test_missing_connector(self):
        self.assertEqual(self.observe([(0, "dc9x00", 1)]), ("inconclusive", 43))

    def test_other_driver(self):
        self.assertEqual(self.observe([(0, "simpledrm", 2)]), ("inconclusive", 43))

    def test_two_display_devices(self):
        self.assertEqual(self.observe([(0, "dc9x00", 2), (1, "dc9x00", 2)]), ("inconclusive", 43))


class Launcher(unittest.TestCase):
    text = (HERE / "omarchy-rango-auto").read_text()

    def test_syntax(self):
        subprocess.run(["bash", "-n", HERE / "omarchy-rango-auto"], check=True)

    def test_uses_the_packaged_witness(self):
        self.assertIn(f"/usr/bin/python3 {LIB}/startup-display-witness.py --launcher-pid", self.text)
        self.assertNotIn("/usr/local/", self.text)

    def decide(self, runtime):
        block = re.search(r"^record=.*?^\}\n", self.text, re.M | re.S).group(0)
        return subprocess.run(["bash", "-euo", "pipefail", "-c", block +
                               "decide '%s\\n' RANGO_AUTO_POWERVR\n"
                               "decide 'RANGO_AUTO_POWERVR_EXIT status=%d elapsed_s=%d\\n' 3 7\necho END"],
                              env={"PATH": "/usr/bin", "XDG_RUNTIME_DIR": str(runtime)},
                              capture_output=True, text=True, check=True)

    def test_decisions_go_to_the_journal_and_the_runtime_directory(self):
        lines = "RANGO_AUTO_POWERVR\nRANGO_AUTO_POWERVR_EXIT status=3 elapsed_s=7\n"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.decide(tmp).stdout, lines + "END\n")
            self.assertEqual((Path(tmp) / "rango-normal-start.log").read_text(), lines)

    def test_a_record_that_cannot_be_written_does_not_stop_the_login(self):
        out = self.decide("/nonexistent")
        self.assertEqual((out.stdout[-4:], out.stderr), ("END\n", ""))

    def test_every_decision_is_recorded(self):
        for line in self.text.splitlines():
            if "RANGO_AUTO_" in line:
                self.assertRegex(line, r"\bdecide '")

    def test_every_fallback_starts_the_stock_software_session(self):
        fallback = "exec /usr/bin/uwsm start -g -1 -e -D Hyprland hyprland.desktop"
        self.assertEqual(self.text.count(fallback), 2)
        for marker in ("RANGO_AUTO_SOFTWARE_PREFLIGHT_FALLBACK", "RANGO_AUTO_SOFTWARE_DISPLAY_FALLBACK",
                       "RANGO_AUTO_SOFTWARE_EARLY_EXIT_FALLBACK", "RANGO_AUTO_POWERVR"):
            self.assertIn(marker, self.text)


class Packaging(unittest.TestCase):
    def test_paths_agree(self):
        pkgbuild = (HERE / "PKGBUILD").read_text()
        desktop = (HERE / "omarchy-rango-auto.desktop").read_text()
        self.assertIn("local lib=usr/lib/omamobile/rango-autologin", pkgbuild)
        self.assertIn(f"Exec={LIB}/omarchy-rango-auto\n", desktop)
        self.assertIn(f"TryExec={LIB}/omarchy-rango-auto\n", desktop)
        for name in ("omarchy-rango-auto", "startup-display-witness.py", "omarchy-rango-auto.desktop",
                     "rango-session-default"):
            self.assertIn(f'"$startdir/{name}"', pkgbuild)


class Switch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        conf = self.root / "etc/sddm.conf.d"
        conf.mkdir(parents=True)
        (conf / "autologin.conf").write_text("[Autologin]\nUser=user\nSession=omarchy.desktop\nRelogin=true\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_switch(self, *args):
        env = dict(os.environ, RANGO_SESSION_ROOT=str(self.root))
        return subprocess.run([HERE / "rango-session-default", *args], env=env,
                              capture_output=True, text=True, check=False)

    def status(self):
        result = self.run_switch("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        return re.fullmatch(r"Automatic login session: (.*)\n", result.stdout).group(1)

    def test_status_reads_the_stock_file(self):
        self.assertEqual(self.status(), "omarchy.desktop")

    def test_switch_both_ways(self):
        self.assertEqual(self.run_switch("powervr").returncode, 0)
        self.assertEqual(self.status(), "omarchy-rango-auto.desktop")
        written = (self.root / "etc/sddm.conf.d/zz-rango-session.conf").read_text()
        self.assertEqual(written.splitlines()[1:], ["[Autologin]", "Session=omarchy-rango-auto.desktop"])
        self.assertEqual(self.run_switch("software").returncode, 0)
        self.assertEqual(self.status(), "omarchy.desktop")
        self.assertEqual(sorted(p.name for p in (self.root / "etc/sddm.conf.d").iterdir()),
                         ["autologin.conf", "zz-rango-session.conf"])

    def test_later_file_overrides_and_is_reported(self):
        (self.root / "etc/sddm.conf.d/zz-rango-software-test.conf").write_text(
            "[Autologin]\nSession=omarchy.desktop\n")
        result = self.run_switch("powervr")
        self.assertEqual(result.returncode, 1)
        self.assertIn("overrides this choice: the effective session is omarchy.desktop", result.stderr)

    def test_other_sections_and_spacing(self):
        (self.root / "etc/sddm.conf.d/10-theme.conf").write_text("[Theme]\nSession=ignored\n")
        (self.root / "etc/sddm.conf").write_text("[Autologin]\n  Session = spaced.desktop  \n")
        self.assertEqual(self.status(), "spaced.desktop")

    def test_usage(self):
        self.assertEqual(self.run_switch().returncode, 2)
        self.assertEqual(self.run_switch("android").returncode, 2)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    unittest.main(verbosity=1)
