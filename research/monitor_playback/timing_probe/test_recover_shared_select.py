"""Offline simulation of recover_shared_select.py on the real images.

The simulated board reproduces what the monitor showed on 2026-12-14: the
"fpga" and "8339" selections also select the controller flash, JEDEC and data
reads are the OR of the selected chips, and erase/program reach every selected
chip. Nothing here opens a USB device.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

try:
    import recover_shared_select as rec
    import install_timing_probe as inst
    from test_bus_view_install import SimulatedSpi
    MISSING = None
except (ImportError, FileNotFoundError) as exc:
    MISSING = str(exc)

IDS = {"5680": 0xEF4014, "fpga": 0xEF4018, "8339": 0xEF4018}
SHARED = {"5680": ("5680",), "fpga": ("5680", "fpga"), "8339": ("5680", "8339")}
ISOLATED = {name: (name,) for name in IDS}


class Dropped(OSError):
    pass


class BoardSpi:
    def __init__(self, memory, wiring=SHARED, drop_at=None, status=(0, 0)):
        self.memory = {k: bytearray(v) for k, v in memory.items()}
        self.wiring, self.drop_at, self.sr = wiring, drop_at, status
        self.active, self.wel, self.programs, self.writes, self.dead = (), False, 0, 0, False

    def select(self, name):
        self.active = self.wiring[name]

    def jedec_id(self):
        value = 0
        for chip in self.active:
            value |= IDS[chip]
        return value.to_bytes(3, "big")

    def read(self, address, length):
        out = bytearray(b"\x00" * length)
        for chip in self.active:
            mem = self.memory[chip]
            a = address % len(mem)
            for i, byte in enumerate(mem[a:a + length]):
                out[i] |= byte
        return bytes(out)

    def transfer(self, command, response_length):
        if self.dead:
            raise Dropped("USB gone")
        op = command[0]
        if op == 0x05:
            return bytes([self.sr[0]])
        if op == 0x35:
            return bytes([self.sr[1]])
        if op == 0x06:
            self.wel = True
            return b""
        assert self.wel and op in (0xD8, 0x02), command[:1]
        self.wel = False
        address = int.from_bytes(command[1:4], "big")
        if op == 0x02:
            self.programs += 1
            if self.drop_at and self.programs == self.drop_at:
                self.dead = True
                # Half the page reaches the chips before the link drops.
                command = command[:4 + 128]
        for chip in self.active:
            mem = self.memory[chip]
            if op == 0xD8:
                assert address % rec.BLOCK_SIZE == 0
                mem[address:address + rec.BLOCK_SIZE] = b"\xff" * rec.BLOCK_SIZE
            else:
                for i, byte in enumerate(command[4:]):
                    mem[address + i] &= byte
        self.writes += 1
        if self.dead:
            raise Dropped("USB gone")
        return b""


@unittest.skipIf(MISSING, f"local flash tooling not available: {MISSING}")
class SharedSelectRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controller, cls.installed, cls.probe, cls.recorder = rec.images()
        # The monitor now: controller as backed up, probe B in the FPGA flash.
        cls.now = {"5680": cls.controller, "fpga": cls.probe, "8339": cls.recorder}

    def recover(self, spi):
        return rec.recover(spi, self.controller, self.installed, self.probe, self.recorder,
                           progress=lambda *a, **k: None)

    def assert_recovered(self, spi):
        self.assertEqual(bytes(spi.memory["5680"]), self.controller)
        self.assertEqual(bytes(spi.memory["fpga"]), self.installed)
        self.assertEqual(bytes(spi.memory["8339"]), self.recorder)
        # After a power cycle the selector isolates chips again; the normal
        # installer check must then see the 18-input image everywhere.
        isolated = SimulatedSpi({k: bytes(v) for k, v in spi.memory.items()})
        receipt = inst.run(isolated, "B", "check", inst.original_images())
        self.assertEqual(set(receipt["fpga_sectors"].values()), {"installed 18-input"})

    def test_preflight_matches_the_diagnosed_state(self):
        spi = BoardSpi(self.now)
        report = rec.preflight(spi, self.controller, self.installed, self.probe, self.recorder,
                               progress=lambda *a, **k: None)
        self.assertEqual(set(report["fpga_selection_sectors"].values()), {"probe B"})
        self.assertEqual(report["controller_sectors_not_matching_backup"], [])
        self.assertEqual(spi.writes, 0)

    def test_full_recovery(self):
        spi = BoardSpi(self.now)
        self.recover(spi)
        self.assert_recovered(spi)

    def resume_after_drop(self, drop_at):
        spi = BoardSpi(self.now, drop_at=drop_at)
        with self.assertRaises(Dropped):
            self.recover(spi)
        again = BoardSpi({k: bytes(v) for k, v in spi.memory.items()})
        report = self.recover(again)
        self.assert_recovered(again)
        return spi, report

    def test_drop_during_step_1(self):
        spi, report = self.resume_after_drop(3 * 256 + 17)
        self.assertNotEqual(bytes(spi.memory["5680"]), self.controller)
        self.assertTrue(report["controller_sectors_not_matching_backup"])
        # Sector 0, the controller's firmware, is still intact at this point.
        self.assertEqual(bytes(spi.memory["5680"][:rec.BLOCK_SIZE]), self.controller[:rec.BLOCK_SIZE])

    def test_firmware_window_is_one_sector_each_way(self):
        order = []
        spi = BoardSpi(self.now)
        transfer = spi.transfer

        def log(command, n):
            if command[0] == 0xD8:
                order.append((spi.active, int.from_bytes(command[1:4], "big")))
            return transfer(command, n)
        spi.transfer = log
        self.recover(spi)
        shared = [o for a, o in order if a == ("5680", "fpga")]
        alone = [o for a, o in order if a == ("5680",)]
        self.assertEqual(shared[-1], 0)
        self.assertEqual(alone[0], 0)
        self.assertEqual(order.index((("5680",), 0)), order.index((("5680", "fpga"), 0)) + 1)

    def test_drop_between_steps(self):
        step1_pages = sum(self.installed[o + p:o + p + 256] != b"\xff" * 256
                          for o in rec.SECTORS for p in range(0, rec.BLOCK_SIZE, 256))
        spi, report = self.resume_after_drop(step1_pages + 1)
        self.assertEqual(bytes(spi.memory["fpga"]), self.installed)

    def test_drop_during_step_2(self):
        step1_pages = sum(self.installed[o + p:o + p + 256] != b"\xff" * 256
                          for o in rec.SECTORS for p in range(0, rec.BLOCK_SIZE, 256))
        self.resume_after_drop(step1_pages + 40)

    def test_protected_controller_is_refused_before_any_write(self):
        spi = BoardSpi(self.now, status=(0x1C, 0))
        with self.assertRaisesRegex(ValueError, "block protection"):
            self.recover(spi)
        self.assertEqual(spi.writes, 0)

    def test_working_selector_is_refused(self):
        spi = BoardSpi(self.now, wiring=ISOLATED)
        with self.assertRaisesRegex(ValueError, "shared-selection ID"):
            self.recover(spi)
        self.assertEqual(spi.writes, 0)

    def test_different_controller_is_refused(self):
        controller = bytearray(self.controller)
        controller[0xA0000] ^= 0x01
        spi = BoardSpi({**self.now, "5680": bytes(controller)})
        with self.assertRaisesRegex(ValueError, "outside the plan"):
            self.recover(spi)
        self.assertEqual(spi.writes, 0)


if __name__ == "__main__":
    unittest.main()
