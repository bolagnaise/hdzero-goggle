#!/usr/bin/env python3
"""Install or undo the timing-probe FPGA image (variant B by default) over USB.

The monitor must be running the 18-input lane diagnostic (FPGA version 0x2C,
installed 2026-12-09, `multilane/usb-install.json`). Only the FPGA's own flash
is written, and only the 64 KiB sectors where the probe image differs from the
installed one: nine, 0x000000-0x080000, for A and B; eight, 0x010000-0x080000,
for C, which leaves sector 0 alone.

Modes
  (none)      Offline only: check the images, the backup and the sector plan.
  --check     Read-only USB: identify all three flash chips, check the recorder
              build, and report which state each of the nine FPGA sectors is in.
  --install   Write the probe image. Requires --confirm with the first 12 hex
              digits of the probe image's SHA-256.
  --undo      Write the installed 18-input image back into the same sectors.
  --resume    With --install or --undo: also accept sectors left part-erased or
              part-programmed by an interrupted run of this tool (every page
              blank or equal to one of the two images) and rewrite them.

Before any erase, every affected sector is read and must already hold either
the installed image or the probe image; anything else stops the run with no
write. Each sector is erased, programmed page by page and every page read back.
If a sector fails, the sectors already written in that run are put back to
what was read from them (see install_monitor_display_test.program).

If both the write and that rollback fail, the last resort is the stock physical
backup (`restore_flash_macos_direct.py recovery/hdz3581-2026-10-07-physical-retry
--write`). Its write path has only been simulated, and it also returns the
recorder to its October 7 state, so the recorder observer would then need
reinstalling.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from build_monitor_display_test import (  # noqa: E402
    changed_blocks, original_images, package_effect, usb_lock,
)
from install_monitor_display_test import program  # noqa: E402
from restore_flash_windows import BLOCK_SIZE, PAGE_SIZE, write_changed_blocks  # noqa: E402

MULTILANE = (HERE.parent / "recovery/selector-register-2026-12-09/usb-video-readback"
             / "multilane/fpga-multilane.img")
INSTALLED_IMAGE_SHA256 = "53e077eb20a86fd7061ad68d0eac4b2f621409d392136713980b50ab1a1171dd"
# Whole 16 MiB FPGA flash after the 18-input install (flash-transition.json).
INSTALLED_FLASH_SHA256 = "7685e89f0ee79fd5725e92df38680ba9cc139064da12042ce65b2d30b60588e0"
IMAGES = {
    "B": (HERE / "fpga-timing-probe-b.img", 0x2E,
          "1ed4f4fa410fae762c4d80ec83ad41e1057ce28ec92dc0e85ee5e1080904200f"),
    "A": (HERE / "fpga-timing-probe.img", 0x2D,
          "df66aeeb3e5e135a9a8dfa6554e57110f8f31d74d7440cd37861747c52d10a3f"),
    # B's logic in logic tiles only, outside sector 0 (B did not configure).
    "C": (HERE / "fpga-timing-probe-c.img", 0x2F,
          "2f721d87416a84db1a6ddc25cf0e3b82001667f7be6f2ba138d7fc48f23aa176"),
    # C without the eight reply-LUT edits; version stays 0x2C.
    "D": (HERE / "fpga-timing-probe-d.img", 0x2C,
          "f89c8b3180b61e48e0dd0e3d163faa411fdd5181995764d5a8febf277ad9ce59"),
    # C's logic with no histogram balancing (tests whether the bit-count checksum matters).
    "E": (HERE / "fpga-timing-probe-e.img", 0x2F,
          "6801d93572132039dd000c735ddaa2d39d05bf9334fdeaa7a2ad2e5552c2435d"),
    # E with the L5 row branches switched on (E's flip-flops were unclocked).
    "F": (HERE / "fpga-timing-probe-f.img", 0x3C,
          "b2ac537d1af392219f2d4f134f4898c1d23a168ff841039c4fb39d9d1e6050f3"),
    # Balancing only: D's 8,176 spare-row fuses plus 8,176 offsets, no new logic.
    "N": (HERE / "fpga-balance-only.img", 0x2C,
          "b4e426c1620ac623f5945ef3a53d6d46c635aa7650c9933cbcd7ca86d0e60a76"),
    # Bisection control: one toggling L5 flip-flop and its LUT, 34 fuses; version stays 0x2C.
    "T": (HERE / "fpga-timing-probe-t.img", 0x2C,
          "775e0db7a574f88a20e9e47dca8faa9ff6dbf080dc46fd836aac164089b7c0e8"),
}
EXPECTED_SECTORS = tuple(range(0, 0x90000, BLOCK_SIZE))
VARIANT_SECTORS = {"A": EXPECTED_SECTORS, "B": EXPECTED_SECTORS,
                   "C": tuple(range(0x10000, 0x90000, BLOCK_SIZE)),
                   "D": tuple(range(0x10000, 0x90000, BLOCK_SIZE)),
                   "E": tuple(range(0x10000, 0x90000, BLOCK_SIZE)),
                   "F": tuple(range(0x10000, 0x90000, BLOCK_SIZE)),
                   "N": tuple(range(0x10000, 0x70000, BLOCK_SIZE)),
                   "T": (0x10000, 0x60000)}
# Recorder sectors read back after the pulse-observer recorder install and
# re-checked by the 18-input install (multilane/usb-install.json).
RECORDER_SECTORS = {
    0x000000: "6f86e58a81f8c64445ea024df57b81248c81dbfc09ba8463fcf7831411ae03d6",
    0x020000: "ddd3a5a0838fcabf348a55a200d85c87e4c66e614adc28aaf781e1cda369785b",
    0x080000: "bedb48ae288cb402f812dc2133559c53db5a2fa3fb045065432432fdcd04ab77",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def flash_states(variant: str, original: dict[str, bytes], multilane: bytes | None = None,
                 probe: bytes | None = None):
    """Return (installed, target) full-chip images for all three chips.

    The controller and recorder entries are the backup's and are only used for
    the identity checks in ``program``; only the FPGA entry is ever written.
    """
    path, _, probe_sha = IMAGES[variant]
    multilane = MULTILANE.read_bytes() if multilane is None else multilane
    probe = path.read_bytes() if probe is None else probe
    if digest(multilane) != INSTALLED_IMAGE_SHA256:
        raise ValueError("The installed 18-input image file is not the expected one")
    if digest(probe) != probe_sha:
        raise ValueError(f"{path.name} is not the verified variant {variant} image")
    if len(probe) != len(multilane):
        raise ValueError("Probe and installed images differ in length")
    installed_fpga = package_effect(original["fpga"], multilane)
    if digest(installed_fpga) != INSTALLED_FLASH_SHA256:
        raise ValueError("Backup plus 18-input image does not give the installed FPGA flash")
    target_fpga = package_effect(original["fpga"], probe)
    sectors = tuple(changed_blocks(installed_fpga, target_fpga))
    if sectors != VARIANT_SECTORS[variant]:
        raise ValueError(f"Unexpected FPGA sector plan {[hex(s) for s in sectors]}")
    if target_fpga[:68] != original["fpga"][:68]:
        # program() identifies the FPGA chip by its unchanged 68-byte header.
        raise ValueError("Probe image changes the FPGA image header")
    installed = {**original, "fpga": installed_fpga}
    return installed, {**original, "fpga": target_fpga}


def check_recorder(spi) -> dict:
    """Read-only: the recorder must still hold the observer build."""
    spi.select("8339")
    found = {}
    for offset, expected in RECORDER_SECTORS.items():
        got = digest(b"".join(spi.read(a, PAGE_SIZE)
                              for a in range(offset, offset + BLOCK_SIZE, PAGE_SIZE)))
        if got != expected:
            raise ValueError(f"Recorder sector {offset:#08x} is not the observer build; no write made")
        found[f"{offset:#08x}"] = got
    return found


def interrupted(data: bytes, offset: int, images: tuple[bytes, ...]) -> bool:
    """True if every page is blank or matches one of ``images`` there."""
    for p in range(0, BLOCK_SIZE, PAGE_SIZE):
        page = data[p:p + PAGE_SIZE]
        if page != b"\xff" * PAGE_SIZE and all(
                page != image[offset + p:offset + p + PAGE_SIZE] for image in images):
            return False
    return True


def read_sector(spi, offset: int) -> bytes:
    return b"".join(spi.read(a, PAGE_SIZE) for a in range(offset, offset + BLOCK_SIZE, PAGE_SIZE))


def sector_states(spi, installed: bytes, target: bytes,
                  sectors: tuple[int, ...] = EXPECTED_SECTORS) -> dict:
    """Read-only: name what each affected FPGA sector holds now."""
    spi.select("fpga")
    states = {}
    for offset in sectors:
        end = offset + BLOCK_SIZE
        data = read_sector(spi, offset)
        states[f"{offset:#08x}"] = (
            "installed 18-input" if data == installed[offset:end] else
            "timing probe" if data == target[offset:end] else
            "interrupted write (use --resume)" if interrupted(data, offset, (installed, target)) else
            f"unknown {digest(data)[:12]}")
    return states


def run(spi, variant: str, operation: str, original: dict[str, bytes], *,
        progress=print, resume: bool = False, **images) -> dict:
    """Do one ``check``, ``install`` or ``undo`` on an open SPI bridge."""
    installed, target = flash_states(variant, original, **images)
    recorder = check_recorder(spi)
    receipt = {"operation": operation, "variant": variant,
               "probe_image_sha256": IMAGES[variant][2],
               "installed_image_sha256": INSTALLED_IMAGE_SHA256,
               "recorder_sectors_checked": recorder,
               "controller_write_attempted": False, "recorder_write_attempted": False}
    if operation == "check":
        # The same identity checks program() makes, with no write.
        for name, jedec in (("5680", "ef4014"), ("fpga", "ef4018"), ("8339", "ef4018")):
            spi.select(name)
            if spi.jedec_id().hex() != jedec:
                raise ValueError(f"Unexpected {name} flash ID")
        receipt["fpga_sectors"] = sector_states(spi, installed["fpga"], target["fpga"],
                                                VARIANT_SECTORS[variant])
        return receipt
    goal = installed if operation == "undo" else target
    repaired = []
    if resume:
        # Finish sectors an interrupted run left blank or half-programmed. Any
        # other content still reaches program(), which refuses it before erase.
        spi.select("fpga")
        for offset in VARIANT_SECTORS[variant]:
            end = offset + BLOCK_SIZE
            data = read_sector(spi, offset)
            if data in (installed["fpga"][offset:end], target["fpga"][offset:end]):
                continue
            if interrupted(data, offset, (installed["fpga"], target["fpga"])):
                progress(f"Rewriting interrupted fpga sector {offset:#08x}", flush=True)
                write_changed_blocks(spi, "fpga", goal["fpga"], "", (offset,), verify_full=False)
                repaired.append(f"{offset:#08x}")
    changes = program(spi, original, installed, target, undo=operation == "undo",
                      progress=progress, chip_names=("fpga",))
    receipt["fpga_interrupted_sectors_rewritten"] = repaired
    receipt["fpga_sectors_written_and_read_back"] = [f"{s:#08x}" for s in changes["fpga"]]
    receipt["fpga_now"] = "18-input" if operation == "undo" else f"timing probe {variant}"
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variant", choices=sorted(IMAGES), default="B")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only USB check")
    mode.add_argument("--install", action="store_true", help="write the probe image")
    mode.add_argument("--undo", action="store_true", help="write the 18-input image back")
    parser.add_argument("--resume", action="store_true",
                        help="rewrite sectors left by an interrupted run (install/undo only)")
    parser.add_argument("--confirm", default="",
                        help="first 12 hex digits of the probe image SHA-256 (install only)")
    args = parser.parse_args()
    original = original_images()
    installed, target = flash_states(args.variant, original)
    if not (args.check or args.install or args.undo):
        print(json.dumps({"offline_check": "passed", "variant": args.variant,
                          "probe_image_sha256": IMAGES[args.variant][2],
                          "fpga_sectors": [f"{s:#08x}" for s in VARIANT_SECTORS[args.variant]],
                          "target_fpga_flash_sha256": digest(target["fpga"])}, indent=1))
        return
    if args.resume and not (args.install or args.undo):
        parser.error("--resume goes with --install or --undo")
    if args.install and args.confirm.lower() != IMAGES[args.variant][2][:12]:
        parser.error("--install needs --confirm with the first 12 digits of the image SHA-256")
    if sys.platform != "darwin":
        parser.error("The direct USB installer requires macOS")
    from backup_flash_macos_direct import LibusbPort, ReadOnlySpi
    from restore_flash_macos_direct import WritableSpi

    operation = "check" if args.check else "undo" if args.undo else "install"
    with usb_lock():
        spi = (ReadOnlySpi if args.check else WritableSpi)(LibusbPort())
        spi.max_scan_chunk = PAGE_SIZE
        spi.open()
        try:
            receipt = run(spi, args.variant, operation, original, resume=args.resume)
        finally:
            spi.close()
    out = HERE / f"usb-{operation}-{args.variant.lower()}.json"
    out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=1))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyError) as error:
        sys.exit(str(error))
