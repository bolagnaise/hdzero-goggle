#!/usr/bin/env python3
"""Read the HDZero Monitor's documented FPGA settings through its CH341 USB bridge.

The published programmer's settings register allow-list remains unchanged; a
separate bounded map exposes the candidate FPGA's diagnostic video-lane
pointers for read-only capture. The I2C packet performs an address-pointer
write followed by a one-byte read; it does not write a setting or flash image.
This is an experimental macOS port of the CH341ReadI2C calls in
hd-zero/hdzero-programmer/ch341.py.
"""

from __future__ import annotations

import argparse
import json
import sys

from ch341_readback import LibusbPort, RELEASE, selector_packet


FPGA_I2C_ADDRESS = 0x65
KNOWN_REGISTERS = {
    "brightness": 0x22,
    "contrast": 0x23,
    "saturation": 0x24,
    "backlight": 0x25,
    "cell_count": 0x26,
    "warning_cell_voltage": 0x27,
    "osd": 0x28,
    "fpga_version": 0xFF,
}
I2C_100_KHZ = bytes((0xAA, 0x61, 0x00))
VIDEO_SAMPLE_REGISTER = 0xFE

# These are the diagnostic lane pointers exposed by the bounded FPGA probe.
# Keep them separate from KNOWN_REGISTERS: that mapping is the published
# programmer settings allow-list and must not silently grow to include probe
# addresses.
VIDEO_LANE_REGISTERS = {
    "C1": 0xC0,
    "D2": 0xC1,
    "D1": 0xC2,
    "E1": 0xC3,
    "F2": 0xC4,
    "F1": 0xC5,
    "G1": 0xC6,
    "E4": 0xC7,
    "E3": 0xC8,
    "F4": 0xC9,
    "F3": 0xCA,
    "G3": 0xCB,
    "H4": 0xCC,
    "H3": 0xCD,
    "H5": 0xCE,
    "H6": 0xCF,
    "C2": 0xD0,
    "D3": 0xD1,
}
VIDEO_LANE_NAMES = tuple(VIDEO_LANE_REGISTERS)
VIDEO_LANE_REPLY_BYTES = frozenset((0x00, 0x80))

# The USB slave exposes the receiver's latched controls in one native byte.
# It is read through a dedicated helper instead of the settings allow-list.
ROUTE_STATE_REGISTER = 0x8D
ROUTE_STATE_BITS = {"source_selector": 0, "data_override": 1, "lcd_gate": 4}


def read_packet(register: int) -> bytes:
    if register not in KNOWN_REGISTERS.values():
        raise ValueError(f"register 0x{register:02x} is not a published monitor setting")
    return _read_packet(register)


def _read_packet(register: int) -> bytes:
    device_write = FPGA_I2C_ADDRESS << 1
    device_read = device_write | 1
    # START, device+W/register, repeated START, device+R/one-byte NACK,
    # STOP. CH341A I2C stream framing uses endpoint 0x02/0x82.
    return bytes((0xAA, 0x74, 0x82, device_write, register,
                  0x74, 0x81, device_read, 0xC0, 0x75, 0x00))


def read_register(port: LibusbPort, register: int) -> int:
    port.write(read_packet(register))
    return port.read(1)[0]


def read_video_sample(port: LibusbPort) -> int:
    """Read the diagnostic register on the candidate FPGA configuration."""
    port.write(_read_packet(VIDEO_SAMPLE_REGISTER))
    return port.read(1)[0]


def read_video_lane(port: LibusbPort, lane: str) -> int:
    """Read one known FPGA video lane without expanding the settings allow-list.

    ``lane`` is deliberately a symbolic name rather than an arbitrary I2C
    pointer.  The capture utility uses this bounded helper for its diagnostic
    round-robin loop; callers cannot accidentally turn an unknown address into
    a write or a general-purpose register reader.
    """
    try:
        register = VIDEO_LANE_REGISTERS[lane]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"unknown FPGA video lane: {lane!r}") from exc
    port.write(_read_packet(register))
    return port.read(1)[0]


# Timing/signature probe (FPGA version 0x2D): sixteen read-only bytes. While
# the register pointer is anywhere in 0xE0-0xEF the probe freezes its readout
# latches, so reading the bank in one burst gives one coherent snapshot.
TIMING_PROBE_REGISTERS = tuple(range(0xE0, 0xF0))


def read_timing_probe_bank(port: LibusbPort) -> list[int]:
    """Read 0xE0-0xEF in order, without any other pointer in between."""
    values = []
    for register in TIMING_PROBE_REGISTERS:
        port.write(_read_packet(register))
        values.append(port.read(1)[0])
    return values


def read_route_state(port: LibusbPort) -> int:
    """Read both route latches at once from the USB-side address 0x65."""
    port.write(_read_packet(ROUTE_STATE_REGISTER))
    return port.read(1)[0]


def read_known_registers(port: LibusbPort) -> dict[str, int]:
    port.open()
    try:
        port.write(selector_packet(RELEASE))
        port.write(I2C_100_KHZ)
        return {name: read_register(port, address)
                for name, address in KNOWN_REGISTERS.items()}
    finally:
        port.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.parse_args()
    del args
    if sys.platform != "darwin":
        parser.error("CH341 hardware access requires macOS")
    try:
        print(json.dumps(read_known_registers(LibusbPort()), indent=2))
    except (OSError, ValueError, TimeoutError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
