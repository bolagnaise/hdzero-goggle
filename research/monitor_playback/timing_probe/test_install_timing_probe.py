"""Offline simulations of the timing-probe installer on the real images.

The simulated SPI holds the backed-up controller, the recorder observer build
and the installed 18-input FPGA flash, all 16 MiB, with 64 KiB erase and
256-byte page-program rules. Nothing here opens a USB device.
Needs the local research tree (backup, recorder build, flash tools).
"""
from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

try:
    import install_timing_probe as inst
    import monitor_pulse_observer
    from test_bus_view_install import SimulatedSpi
    MISSING = None
except (ImportError, FileNotFoundError) as exc:  # branch checkout without the local tools
    MISSING = str(exc)
    SimulatedSpi = object

if not MISSING:
    BLOCK = inst.BLOCK_SIZE
    SECTORS = inst.EXPECTED_SECTORS


def sha(data) -> str:
    return hashlib.sha256(bytes(data)).hexdigest()


class FailingSpi(SimulatedSpi):
    """Raise on the n-th page program, and on every later write if ``sticky``."""

    def __init__(self, memory, fail_at, sticky=False):
        super().__init__(memory)
        self.fail_at, self.sticky, self.programs = fail_at, sticky, 0

    def transfer(self, command, response_length):
        if command[0] == 0x02 and self.write_enabled:
            self.programs += 1
            if self.programs == self.fail_at or (self.sticky and self.programs > self.fail_at):
                self.write_enabled = False
                raise OSError("simulated USB failure")
        return super().transfer(command, response_length)


@unittest.skipIf(MISSING, f"local flash tooling not available: {MISSING}")
class TimingProbeInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original, _, _, observer, _ = monitor_pulse_observer.make_images()
        cls.original = inst.original_images()
        cls.installed, cls.target = inst.flash_states("B", cls.original)
        # Monitor as it is now: backup controller, observer recorder, 18-input FPGA.
        cls.monitor = {"5680": cls.original["5680"], "8339": observer["8339"],
                       "fpga": cls.installed["fpga"]}

    def run_op(self, spi, operation, **kw):
        return inst.run(spi, "B", operation, self.original, progress=lambda *a, **k: None, **kw)

    def assert_fpga(self, spi, image):
        self.assertEqual(bytes(spi.memory["fpga"]), image["fpga"])

    def test_plan(self):
        self.assertEqual(sha(self.installed["fpga"]), inst.INSTALLED_FLASH_SHA256)
        self.assertEqual(SECTORS, tuple(range(0, 0x90000, BLOCK)))
        self.assertEqual(inst.changed_blocks(self.installed["fpga"], self.target["fpga"]), list(SECTORS))
        _, target_a = inst.flash_states("A", self.original)
        self.assertEqual(inst.changed_blocks(self.installed["fpga"], target_a["fpga"]), list(SECTORS))

    def test_check_is_read_only(self):
        spi = SimulatedSpi(self.monitor)
        receipt = self.run_op(spi, "check")
        self.assertEqual(spi.writes, 0)
        self.assertEqual(set(receipt["fpga_sectors"].values()), {"installed 18-input"})

    def test_install_retry_and_undo(self):
        spi = SimulatedSpi(self.monitor)
        receipt = self.run_op(spi, "install")
        self.assertEqual(receipt["fpga_sectors_written_and_read_back"], [f"{s:#08x}" for s in SECTORS])
        self.assert_fpga(spi, self.target)
        self.assertEqual({chip for chip, _, _ in spi.write_log}, {"fpga"})
        self.assertTrue(all(addr < 0x90000 for _, _, addr in spi.write_log))
        self.assertEqual(sum(op == 0xD8 for _, op, _ in spi.write_log), len(SECTORS))
        self.assertEqual(spi.memory["8339"], bytearray(self.monitor["8339"]))
        self.assertEqual(spi.memory["5680"], bytearray(self.monitor["5680"]))
        self.assertEqual(set(self.run_op(SimulatedSpi({**self.monitor, "fpga": self.target["fpga"]}),
                                         "check")["fpga_sectors"].values()), {"timing probe"})
        writes = spi.writes
        self.assertEqual(self.run_op(spi, "install")["fpga_sectors_written_and_read_back"], [])
        self.assertEqual(spi.writes, writes)
        self.run_op(spi, "undo")
        self.assert_fpga(spi, self.installed)
        self.assertEqual(sha(spi.memory["fpga"]), inst.INSTALLED_FLASH_SHA256)

    def test_interrupted_write_rolls_back(self):
        # Fail inside the fourth sector: three are written, then all are put back.
        spi = FailingSpi(self.monitor, fail_at=3 * 256 + 10)
        with self.assertRaisesRegex(OSError, "simulated USB failure"):
            self.run_op(spi, "install")
        self.assert_fpga(spi, self.installed)
        self.run_op(spi, "install")
        self.assert_fpga(spi, self.target)

    def test_interrupted_undo_rolls_back(self):
        spi = FailingSpi({**self.monitor, "fpga": self.target["fpga"]}, fail_at=5 * 256 + 1)
        with self.assertRaisesRegex(OSError, "simulated USB failure"):
            self.run_op(spi, "undo")
        self.assert_fpga(spi, self.target)

    def test_lost_connection_needs_resume(self):
        # The bridge stops for good mid-sector: the rollback fails too.
        spi = FailingSpi(self.monitor, fail_at=2 * 256 + 40, sticky=True)
        with self.assertRaisesRegex(RuntimeError, "could not be restored"):
            self.run_op(spi, "install")
        reconnect = SimulatedSpi({name: bytes(data) for name, data in spi.memory.items()})
        states = self.run_op(reconnect, "check")["fpga_sectors"]
        self.assertIn("interrupted write (use --resume)", states.values())
        with self.assertRaisesRegex(ValueError, "unknown preimage"):
            self.run_op(reconnect, "install")
        self.assertEqual(reconnect.writes, 0)
        receipt = self.run_op(reconnect, "install", resume=True)
        self.assertTrue(receipt["fpga_interrupted_sectors_rewritten"])
        self.assert_fpga(reconnect, self.target)
        # The same state can instead be taken back to the 18-input image.
        back = SimulatedSpi({name: bytes(data) for name, data in spi.memory.items()})
        self.run_op(back, "undo", resume=True)
        self.assert_fpga(back, self.installed)

    def test_unknown_fpga_content_stops_before_any_write(self):
        memory = dict(self.monitor)
        fpga = bytearray(memory["fpga"])
        fpga[0x40000 + 0x1234] ^= 0x01
        memory["fpga"] = bytes(fpga)
        spi = SimulatedSpi(memory)
        with self.assertRaisesRegex(ValueError, "unknown preimage"):
            self.run_op(spi, "install", resume=True)
        self.assertEqual(spi.writes, 0)

    def test_wrong_recorder_stops_before_any_write(self):
        recorder = bytearray(self.monitor["8339"])
        recorder[0x20000 + 7] ^= 0x80
        spi = SimulatedSpi({**self.monitor, "8339": bytes(recorder)})
        with self.assertRaisesRegex(ValueError, "Recorder sector 0x020000"):
            self.run_op(spi, "install")
        self.assertEqual(spi.writes, 0)

    def test_wrong_image_is_refused(self):
        probe = bytearray(inst.IMAGES["B"][0].read_bytes())
        probe[1000] ^= 1
        with self.assertRaisesRegex(ValueError, "not the verified variant B image"):
            inst.flash_states("B", self.original, probe=bytes(probe))


if __name__ == "__main__":
    unittest.main()
