#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Synthetic-only tests for tools/rango-modem-provision."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/rango-modem-provision"
CDT = "0x00120906000100000000000000000000"
NV_NAMES = (
    "efs.img", "efs_backup.img", "modem_userdata.img", "persist.img",
    "modem_a.img", "modem_b.img",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RangoModemProvisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bootconfig = self.root / "bootconfig"
        self.backup = self.root / "backup"
        self.backup.mkdir()
        self.output = self.root / "staged"
        self.write_bootconfig()
        self.make_backup()

    def tearDown(self):
        self.temp.cleanup()

    def write_bootconfig(self, cdt=CDT, slot="_b", duplicate=False):
        text = f'androidboot.slot_suffix = "{slot}"\nandroidboot.cdt_hwid = "{cdt}"\n'
        if duplicate:
            text += f'androidboot.cdt_hwid = "{cdt}"\n'
        self.bootconfig.write_text(text, encoding="ascii")
        os.chmod(self.bootconfig, 0o600)

    def make_backup(self):
        sums = []
        partitions = []
        for name in NV_NAMES:
            content = ("synthetic NV data for " + name).encode()
            path = self.backup / name
            path.write_bytes(content)
            sums.append(f"{digest(path)}  {name}")
            part = name[:-4]
            partitions.append(f"{part} /dev/fake ro=1 mounted=0 {len(content)}")
        (self.backup / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="ascii")
        (self.backup / "partitions.txt").write_text("\n".join(partitions) + "\n", encoding="ascii")
        (self.backup / "NV-BACKUP").write_text(
            "device: rango\ndate: synthetic\n", encoding="ascii")
        os.chmod(self.backup, 0o700)
        for path in self.backup.iterdir():
            os.chmod(path, 0o600)

    def run_tool(self, *args):
        return subprocess.run([str(TOOL), *map(str, args)], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def stage(self):
        return self.run_tool("stage", "--bootconfig", self.bootconfig,
                             "--nv-backup", self.backup, "--out", self.output)

    def test_stage_and_independent_source_verification(self):
        result = self.stage()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(CDT, result.stdout + result.stderr)
        props = self.output / "var/lib/omamobile-vendor/modem/props.conf"
        self.assertEqual(props.read_text().splitlines(), [
            f"ro.boot.cdt_hwid={CDT}", f"persist.vendor.modem.cdt_hwid={CDT}"])
        self.assertEqual(props.stat().st_mode & 0o777, 0o600)
        sums = self.output / "etc/omamobile/modem-nv.sha256"
        self.assertEqual(sums.stat().st_mode & 0o777, 0o600)
        self.assertEqual([line.split("  ", 1)[1] for line in sums.read_text().splitlines()], list(NV_NAMES))
        self.assertEqual((self.output.stat().st_mode & 0o777), 0o700)
        verified = self.run_tool("verify", self.output, "--bootconfig", self.bootconfig,
                                 "--nv-backup", self.backup)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertNotIn(CDT, verified.stdout + verified.stderr)
        self.assertIn("no device contacted", verified.stdout)

    def test_bootconfig_must_be_slot_b_and_unambiguous(self):
        self.write_bootconfig(slot="_a")
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())
        self.write_bootconfig(duplicate=True)
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())

    def test_cdt_requires_complete_nonzero_fields(self):
        for cdt in ("0xinvalid", "0x00000906000100000000000000000000",
                    "0x00120006000100000000000000000000",
                    "0x00120900000100000000000000000000"):
            with self.subTest(cdt=cdt):
                self.write_bootconfig(cdt=cdt)
                result = self.stage()
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(cdt, result.stdout + result.stderr)
                self.assertFalse(self.output.exists())

    def test_backup_must_be_rango_readonly_and_hash_verified(self):
        (self.backup / "NV-BACKUP").write_text("device: cheetah\n")
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        (self.backup / "NV-BACKUP").write_text("device: rango\n")
        first = self.backup / "efs.img"
        first.write_bytes(b"tampered")
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())

    def test_missing_duplicate_or_malformed_nv_sum_is_refused(self):
        sums = self.backup / "SHA256SUMS"
        original = sums.read_text()
        sums.write_text("\n".join(original.splitlines()[:-1]) + "\n")
        self.assertNotEqual(self.stage().returncode, 0)
        sums.write_text(original + original.splitlines()[0] + "\n")
        self.assertNotEqual(self.stage().returncode, 0)
        sums.write_text(original + "malformed\n")
        self.assertNotEqual(self.stage().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_preexisting_output_is_never_overwritten(self):
        self.output.mkdir()
        marker = self.output / "keep"
        marker.write_text("unchanged")
        result = self.stage()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(marker.read_text(), "unchanged")

    def test_verify_detects_source_mismatch_and_staged_tampering(self):
        self.assertEqual(self.stage().returncode, 0)
        wrong_boot = self.root / "wrong-bootconfig"
        wrong_boot.write_text(f'androidboot.slot_suffix = "_b"\nandroidboot.cdt_hwid = "{CDT[:-2]}01"\n')
        self.assertNotEqual(self.run_tool("verify", self.output, "--bootconfig", wrong_boot,
                                          "--nv-backup", self.backup).returncode, 0)
        wrong_backup = self.root / "wrong-backup"
        wrong_backup.mkdir()
        for path in self.backup.iterdir():
            target = wrong_backup / path.name
            target.write_bytes(path.read_bytes())
        (wrong_backup / "NV-BACKUP").write_text("device: rango\n")
        altered = wrong_backup / "efs.img"
        altered.write_bytes(b"another synthetic NV image")
        sums = wrong_backup / "SHA256SUMS"
        sum_lines = sums.read_text().splitlines()
        sum_lines = [f"{digest(altered)}  efs.img" if line.endswith("  efs.img") else line
                     for line in sum_lines]
        sums.write_text("\n".join(sum_lines) + "\n")
        self.assertNotEqual(self.run_tool("verify", self.output, "--bootconfig", self.bootconfig,
                                          "--nv-backup", wrong_backup).returncode, 0)
        props = self.output / "var/lib/omamobile-vendor/modem/props.conf"
        props.write_text(props.read_text() + "ro.hardware=cheetah\n")
        self.assertNotEqual(self.run_tool("verify", self.output).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
