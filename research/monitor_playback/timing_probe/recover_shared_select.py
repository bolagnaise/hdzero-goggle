#!/usr/bin/env python3
"""Put the 18-input FPGA image back while the FPGA is unconfigured.

Situation (2026-12-14, after installing timing-probe image B): the FPGA no
longer configures, the I2C settings read 0xFF, and the flash selector no longer
isolates chips. Selecting "5680" gives the controller flash alone. Selecting
"fpga" or "8339" also selects the controller flash: JEDEC reads ef401c
(ef4014 | ef4018) and data reads are the bitwise OR of the two chips.

Recovery, all over the CH341 programmer:
  1. Through the "fpga" selection, erase and program sectors 0x000000-0x080000
     with the installed 18-input image. The controller flash receives the same
     erase and the same bytes at the same moment, so the OR read-back of every
     page must equal the image page exactly.
  2. Through the "5680" selection, which still isolates the controller, write
     its backed-up bytes back into those nine sectors, verify every page, then
     hash the whole 1 MiB controller flash against the October backup.
  3. Full power removal. The FPGA should load the 18-input image, the selector
     works again, and install_timing_probe.py --check confirms all three chips.

Re-running is always safe: it repeats both steps from the start. If USB drops
during or between the steps, run it again; until step 2 completes the
controller flash is not its firmware, so do not power-cycle in between.

Modes: no flags = offline plan; --check = read-only USB; --write --confirm
RESTORE-18-INPUT performs steps 1 and 2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import install_timing_probe as inst  # noqa: E402
from build_monitor_display_test import original_images, usb_lock  # noqa: E402
from restore_flash_windows import BLOCK_SIZE, PAGE_SIZE, wait_ready  # noqa: E402

SECTORS = inst.EXPECTED_SECTORS
CONFIRM = "RESTORE-18-INPUT"
CONTROLLER_SIZE = 1 << 20
# W25Q status register 1: BP0-BP2, TB, SEC; register 2: CMP. Any set may block erase.
SR1_PROTECT, SR2_CMP = 0x7C, 0x40


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ored(a: bytes, b: bytes) -> bytes:
    return bytes(x | y for x, y in zip(a, b))


def controller_firmware_sectors(controller: bytes) -> list[int]:
    return [o for o in SECTORS if controller[o:o + BLOCK_SIZE] != b"\xff" * BLOCK_SIZE]


def images():
    """Return (controller backup, installed 18-input FPGA flash, probe B FPGA flash, recorder)."""
    import monitor_pulse_observer
    original = original_images()
    installed, target = inst.flash_states("B", original)
    observer = monitor_pulse_observer.make_images()[3]["8339"]
    controller = original["5680"]
    if len(controller) != CONTROLLER_SIZE:
        raise ValueError("Unexpected controller backup size")
    if controller_firmware_sectors(controller) != [0]:
        raise ValueError("Controller firmware is not confined to sector 0; revisit the write order")
    return controller, installed["fpga"], target["fpga"], observer


def read_range(spi, start: int, length: int) -> bytes:
    return b"".join(spi.read(a, PAGE_SIZE) for a in range(start, start + length, PAGE_SIZE))


def status(spi) -> tuple[int, int]:
    return spi.transfer(b"\x05", 1)[0], spi.transfer(b"\x35", 1)[0]


def preflight(spi, controller, installed, probe, recorder, progress=print) -> dict:
    """Read-only. Confirms the shared-selection model before anything is written."""
    report = {}
    spi.select("5680")
    if spi.jedec_id().hex() != "ef4014":
        raise ValueError("Controller selection does not give the controller flash alone")
    sr1, sr2 = status(spi)
    report["controller_status"] = [f"{sr1:#04x}", f"{sr2:#04x}"]
    if sr1 & SR1_PROTECT or sr2 & SR2_CMP:
        raise ValueError("Controller flash has block protection set; an erase would not reach it")
    progress("Reading the controller flash", flush=True)
    current = read_range(spi, 0, CONTROLLER_SIZE)
    outside = [o for o in range(0, CONTROLLER_SIZE, BLOCK_SIZE) if o not in SECTORS
               and current[o:o + BLOCK_SIZE] != controller[o:o + BLOCK_SIZE]]
    if outside:
        raise ValueError(f"Controller flash differs from the backup outside the plan at {outside[:4]}")
    touched = [f"{o:#08x}" for o in SECTORS if current[o:o + BLOCK_SIZE] != controller[o:o + BLOCK_SIZE]]
    report["controller_sectors_not_matching_backup"] = touched

    spi.select("8339")
    if spi.jedec_id().hex() != "ef401c":
        raise ValueError("Recorder selection no longer shows the shared-selection ID; re-diagnose")
    for offset in inst.RECORDER_SECTORS:
        got = read_range(spi, offset, BLOCK_SIZE)
        if got != ored(current[offset:offset + BLOCK_SIZE], recorder[offset:offset + BLOCK_SIZE]):
            raise ValueError(f"Recorder sector {offset:#08x} is not controller OR observer build")

    spi.select("fpga")
    if spi.jedec_id().hex() != "ef401c":
        raise ValueError("FPGA selection no longer shows the shared-selection ID; re-diagnose")
    sr1, sr2 = status(spi)
    report["shared_status"] = [f"{sr1:#04x}", f"{sr2:#04x}"]
    if sr1 & SR1_PROTECT or sr2 & SR2_CMP:
        raise ValueError("A flash on the FPGA selection has block protection set")
    states = {}
    for offset in SECTORS:
        end = offset + BLOCK_SIZE
        got = read_range(spi, offset, BLOCK_SIZE)
        states[f"{offset:#08x}"] = (
            "probe B" if got == ored(current[offset:end], probe[offset:end]) else
            "18-input" if got == ored(current[offset:end], installed[offset:end]) else
            f"other {digest(got)[:12]}")
    report["fpga_selection_sectors"] = states
    return report


def erase_and_program(spi, name: str, image: bytes, offset: int) -> None:
    """Erase one sector and program it; every page must read back exactly."""
    spi.select(name)
    spi.transfer(b"\x06", 0)
    spi.transfer(bytes((0xD8, offset >> 16 & 0xFF, offset >> 8 & 0xFF, 0)), 0)
    wait_ready(spi, 120)
    for address in range(offset, offset + BLOCK_SIZE, PAGE_SIZE):
        page = image[address:address + PAGE_SIZE]
        if page != b"\xff" * PAGE_SIZE:
            spi.transfer(b"\x06", 0)
            spi.transfer(bytes((0x02, address >> 16 & 0xFF, address >> 8 & 0xFF, 0)) + page, 0)
            wait_ready(spi, 10)
        if spi.read(address, PAGE_SIZE) != page:
            raise OSError(f"{name}: read-back mismatch at {address:#08x}")


def recover(spi, controller, installed, probe, recorder, progress=print) -> dict:
    report = preflight(spi, controller, installed, probe, recorder, progress)
    # The controller's firmware is all in its sector 0 (sectors 1-8 are blank),
    # so sector 0 goes last in step 1 and first in step 2: the firmware is
    # absent only while one shared sector and one controller sector are written.
    for offset in SECTORS[1:] + SECTORS[:1]:
        progress(f"Step 1: FPGA and controller sector {offset:#08x} <- 18-input image", flush=True)
        erase_and_program(spi, "fpga", installed, offset)
    for offset in SECTORS:
        progress(f"Step 2: controller sector {offset:#08x} <- October backup", flush=True)
        erase_and_program(spi, "5680", controller, offset)
    spi.select("5680")
    if digest(read_range(spi, 0, CONTROLLER_SIZE)) != digest(controller):
        raise OSError("Controller flash does not hash to the backup after step 2")
    spi.select("fpga")
    for offset in SECTORS:
        end = offset + BLOCK_SIZE
        if read_range(spi, offset, BLOCK_SIZE) != ored(controller[offset:end], installed[offset:end]):
            raise OSError(f"FPGA selection sector {offset:#08x} is not controller OR 18-input")
    report["result"] = "18-input image written to the FPGA flash; controller flash equals the backup"
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()
    data = images()
    if not (args.check or args.write):
        print(json.dumps({"offline": "passed", "sectors": [f"{s:#08x}" for s in SECTORS],
                          "controller_backup_sha256": digest(data[0])}, indent=1))
        return
    if args.write and args.confirm != CONFIRM:
        parser.error(f"--write needs --confirm {CONFIRM}")
    from backup_flash_macos_direct import LibusbPort
    from restore_flash_macos_direct import WritableSpi

    class StatusReadingSpi(WritableSpi):
        """WritableSpi that also lets status register 2 (0x35) through for reading."""

        def transfer(self, command, response_length):
            if command == b"\x35" and response_length == 1:
                return self._exchange(command, response_length)
            if args.check and command not in (b"\x05",) and command[:1] not in (b"\x9f", b"\x03"):
                raise ValueError("check mode is read-only")
            return super().transfer(command, response_length)

    with usb_lock():
        spi = StatusReadingSpi(LibusbPort())
        spi.max_scan_chunk = PAGE_SIZE
        spi.open()
        try:
            report = (preflight if args.check else recover)(spi, *data)
        finally:
            spi.close()
    name = "recovery-check" if args.check else "recovery-write"
    (HERE / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyError) as error:
        sys.exit(str(error))
