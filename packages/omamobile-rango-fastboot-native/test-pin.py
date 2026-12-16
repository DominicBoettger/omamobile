#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the complete helper notes pin without reading a live target."""

from pathlib import Path
import runpy
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

here = Path(__file__).resolve().parent
code = runpy.run_path(str(here / "rango-fastboot-native"))
Refused = code["Refused"]
boot = "bc5cda8f-1021-47d3-bcda-623718c4405f"


class NotesPinTests(unittest.TestCase):
    def test_exact_paired_notes_preserve_guarded_slot_b_identity(self):
        # The paired kernels: K2.5 (rango-tested/laguna-k2-5-6, boot.img
        # 2c166eb6) and K2.5-9 (rango-tested/laguna-k2-5-9, boot.img 720a8328).
        # K2.3 (boot.img 2a87efde) that 0.1.1-19 to -21 paired,
        # K2.4 (boot.img 854690a4) that 0.1.1-20 paired,
        # K2.2 (boot.img e3c52458) that 0.1.1-18 and -19 paired, K2.1 (boot.img
        # 3cf40b1e) that 0.1.1-16 to -18 paired, the superseded K2.2 build that
        # 0.1.1-17 paired (rango-tested/laguna-k2-3, boot.img c455b849), K2
        # (boot.img 9c552b01) that 0.1.1-15 and -16 paired, K1 (boot.img
        # 12ffa285) that 0.1.1-14 and -15 paired, the d120 kernel (boot.img
        # 4c490743) that 0.1.1-13 and -14 paired and the d120 DSI kernel
        # (boot.img 1d342241) that 0.1.1-12 paired are refused.
        notes = bytes.fromhex((here / "kernel-laguna-k2-5-6.notes.hex").read_text())
        k259_notes = bytes.fromhex((here / "kernel-laguna-k2-5-9.notes.hex").read_text())
        k23_notes = bytes.fromhex((here / "kernel-laguna-k2-4.notes.hex").read_text())
        k24_notes = bytes.fromhex((here / "kernel-laguna-k2-5-3.notes.hex").read_text())
        k22_notes = bytes.fromhex((here / "kernel-laguna-k2-3-2.notes.hex").read_text())
        k21_notes = bytes.fromhex((here / "kernel-laguna-k2-2.notes.hex").read_text())
        k22_old_notes = bytes.fromhex((here / "kernel-laguna-k2-3.notes.hex").read_text())
        k2_notes = bytes.fromhex((here / "kernel-laguna-k2-1.notes.hex").read_text())
        k1_notes = bytes.fromhex((here / "kernel-laguna-k1-1.notes.hex").read_text())
        d120_notes = bytes.fromhex((here / "kernel-d120-wdt-aoc.notes.hex").read_text())
        dsi_notes = bytes.fromhex((here / "kernel.notes.hex").read_text())
        baseline_notes = bytes.fromhex((here / "kernel-99fab-test.notes.hex").read_text())
        old_d120_notes = bytes.fromhex((here / "kernel-d120-previous-test.notes.hex").read_text())
        neutral_notes = bytes.fromhex((here / "kernel-d120-neutral-test.notes.hex").read_text())
        self.assertEqual(code["PAIRED_NOTES"], (notes, k259_notes))
        machine = code["Machine"]()
        dt = "/sys/firmware/devicetree/base"
        scratch = f"{dt}/soc/spmi@53f1000/max77779sp@1"
        note_path = "/sys/kernel/notes"
        values = {note_path: notes, f"{dt}/compatible": b"google,lga-rango\0google,lga\0",
                  f"{scratch}/compatible": b"maxim,max77779sp-spmi\0",
                  f"{scratch}/reg": b"\0\0\0\x01\0\0\0\0"}
        machine.bytes = values.__getitem__
        machine.text = Mock(return_value=boot + "\n")
        os_fixture = Mock()
        os_fixture.uname.return_value = SimpleNamespace(machine="aarch64")
        os_fixture.geteuid.return_value = 0
        os_fixture.getpid.return_value = 7
        os_fixture.path.samefile.return_value = True
        bootconfig = Mock()
        bootconfig.exists.return_value = True
        bootconfig.read_text.return_value = 'androidboot.slot_suffix = "_b"\n'
        marker = Mock()
        marker.stat.return_value = SimpleNamespace(st_mode=stat.S_IFREG, st_uid=0)
        marker.read_text.return_value = boot + "\n"
        ready = Mock()
        ready.stat.side_effect = FileNotFoundError
        path = {"/proc/bootconfig": bootconfig, "/var/lib/omamobile/root-boot-pending": marker,
                "/var/lib/omamobile/root-boot-ready": ready}
        with patch.dict(code["Machine"].identity.__globals__, os=os_fixture, Path=path.__getitem__):
            self.assertEqual(machine.identity(), boot)
            # K2.5-9 is paired as well
            values[note_path] = k259_notes
            self.assertEqual(machine.identity(), boot)
            values[note_path] = notes
            for other in (bytes.fromhex((here / "kernel-e28-test.notes.hex").read_text()), baseline_notes, old_d120_notes, neutral_notes, dsi_notes, d120_notes, k1_notes, k2_notes, k21_notes, k22_old_notes, k22_notes, k23_notes, k24_notes, notes[:-1], notes + b"\0", notes[:-1] + bytes([notes[-1] ^ 1]),
                          k259_notes[:-1] + bytes([k259_notes[-1] ^ 1])):
                with self.subTest(notes=other.hex()):
                    values[note_path] = other
                    with self.assertRaisesRegex(Refused, "kernel is not the paired RSBM build"):
                        machine.identity()
            values[note_path] = notes
            bootconfig.read_text.return_value = 'androidboot.slot_suffix = "_a"\n'
            with self.assertRaisesRegex(Refused, "requires a bootloader-reported guarded Slot B"):
                machine.identity()
            bootconfig.read_text.return_value = 'androidboot.slot_suffix = "_b"\n'
            marker.read_text.return_value = "prior boot\n"
            with self.assertRaisesRegex(Refused, "guarded boot marker is missing or different"):
                machine.identity()
            # rango-boot-ready renamed the pending marker after USB SSH came up.
            marker.stat.side_effect = FileNotFoundError
            ready.stat.side_effect = None
            ready.stat.return_value = SimpleNamespace(st_mode=stat.S_IFREG, st_uid=0)
            ready.read_text.return_value = boot + "\n"
            self.assertEqual(machine.identity(), boot)
            for mode, uid, text in ((stat.S_IFREG, 0, "prior boot\n"), (stat.S_IFLNK, 0, boot + "\n"),
                                    (stat.S_IFDIR, 0, boot + "\n"), (stat.S_IFREG, 1000, boot + "\n")):
                with self.subTest(mode=mode, uid=uid, text=text):
                    ready.stat.return_value = SimpleNamespace(st_mode=mode, st_uid=uid)
                    ready.read_text.return_value = text
                    with self.assertRaisesRegex(Refused, "guarded boot marker is missing or different"):
                        machine.identity()
            ready.stat.side_effect = FileNotFoundError
            with self.assertRaisesRegex(Refused, "guarded boot marker is missing or different"):
                machine.identity()


if __name__ == "__main__":
    unittest.main(verbosity=2)
