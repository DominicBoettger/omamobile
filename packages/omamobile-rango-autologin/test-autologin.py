#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for omamobile-rango-autologin. Run: python3 -B test-autologin.py"""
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


class Launcher(unittest.TestCase):
    text = (HERE / "omarchy-rango-auto").read_text()

    def test_syntax(self):
        subprocess.run(["bash", "-n", HERE / "omarchy-rango-auto"], check=True)

    def test_uses_the_packaged_witness(self):
        self.assertIn(f"/usr/bin/python3 {LIB}/startup-display-witness.py --launcher-pid", self.text)
        self.assertNotIn("/usr/local/", self.text)

    def test_every_fallback_starts_the_stock_software_session(self):
        fallback = "exec /usr/bin/uwsm start -g -1 -e -D Hyprland hyprland.desktop"
        self.assertEqual(self.text.count(fallback), 2)
        for marker in ("RANGO_AUTO_SOFTWARE_PREFLIGHT_FALLBACK", "RANGO_AUTO_SOFTWARE_DISPLAY_FALLBACK",
                       "RANGO_AUTO_SOFTWARE_EARLY_EXIT_FALLBACK", "RANGO_AUTO_POWERVR"):
            self.assertIn(marker, self.text)

    def test_powervr_start_asks_for_120_hz_and_the_fallback_does_not(self):
        export = "export OMAMOBILE_RANGO_NATIVE_120=1\n"
        self.assertEqual(self.text.count(export), 1)
        self.assertNotIn("OMAMOBILE_RANGO_NATIVE_120=0", self.text)
        start = self.text.index('"$profile/start"')
        self.assertLess(self.text.index(export), start)
        unset = self.text.index("unset OMAMOBILE_RANGO_NATIVE_120")
        self.assertLess(start, unset)
        self.assertLess(unset, self.text.rindex("exec /usr/bin/uwsm start -g -1 -e -D Hyprland hyprland.desktop"))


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
