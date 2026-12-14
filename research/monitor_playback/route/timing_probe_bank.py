"""Decode the timing and frame-signature registers 0xE0-0xEF (FPGA version 0x2D, or 0x2E/0x2F for the reduced variant).

Self-contained so the USB capture tool can import it. The counters are
Fibonacci LFSRs: bit i of a state is s[i], each count s[i] <= s[i-1] and
s[0] <= XNOR of the tap bits (numbered 1..width). A count starts at state zero.
Some registers hold the complement of the state; decode undoes that.
"""
from __future__ import annotations

BANK_FIRST = 0xE0
BANK_LAST = 0xEF
TIMING_PROBE_VERSION = 0x2D
# Version reply -> registers that image fills. Variant B (0x2E) leaves out the
# L5-per-window count and the C2 timers; those bytes read zero (decoded None).
TIMING_PROBE_VERSIONS = {
    0x2D: ("frame_sequence", "l5_per_window", "window_sequence", "d3_period",
           "c2_active", "c2_runs", "signature"),
    0x2E: ("frame_sequence", "window_sequence", "d3_period", "signature"),
    # Variant C: B's logic, rebuilt in logic tiles only.
    0x2F: ("frame_sequence", "window_sequence", "d3_period", "signature"),
    0x3C: ("frame_sequence", "window_sequence", "d3_period", "signature"),
}
# Maximal-length tap sets (Xilinx XAPP052).
TAPS = {8: (8, 6, 5, 4), 12: (12, 6, 4, 1), 16: (16, 15, 13, 4), 24: (24, 23, 22, 17)}
# name: (offset from 0xE0, bytes, LFSR width, value added after decode or None
#        for a raw value, bits stored complemented)
REGISTERS = {
    "frame_sequence": (0x0, 1, 8, 0, False),
    "l5_per_window": (0x1, 3, 24, 1, True),
    "window_sequence": (0x4, 3, 24, 0, False),
    "d3_period": (0x7, 3, 24, 1, True),
    "c2_active": (0xA, 2, 16, 1, True),
    "c2_runs": (0xC, 2, 12, 0, True),
    "signature": (0xE, 2, 16, None, True),
}
# Reference clock cycles per measurement window (12-bit prescaler period).
REF_CYCLES_PER_WINDOW = 4095
NOTES = {
    "frame_sequence": "D3 rising edges seen, modulo 255; stops while the bank is frozen",
    "l5_per_window": "L5 clock edges in the last completed window of 4,095 reference-clock cycles",
    "window_sequence": "windows completed since power-up, modulo 2^24 - 1",
    "d3_period": "L5 clock edges between the last two D3 rising edges (one frame)",
    "c2_active": "L5 clock edges in the last completed C2 high run (one line)",
    "c2_runs": "C2 high runs started within the last frame (lines)",
    "signature": "16-bit MISR of the 16 data inputs on every L5 edge with C2 high, last frame",
}


class Decoder:
    """Baby-step giant-step inverse of the counter step from the zero state."""

    def __init__(self, width: int):
        self.width = width
        self.period = (1 << width) - 1
        self.mask = self.period
        self.m = 1 << ((width + 1) // 2)
        # The complemented sequence t = ~s is linear: t' = A t.
        cols = []
        for bit in range(width):
            v = 1 << bit
            for _ in range(self.m):
                v = self.linear(v)
            cols.append(v)
        self.giant = {}
        t = self.mask
        for i in range(self.period // self.m + 2):
            self.giant.setdefault(t, i * self.m)
            out = 0
            for bit in range(width):
                if (t >> bit) & 1:
                    out ^= cols[bit]
            t = out

    def linear(self, t: int) -> int:
        fb = 0
        for tap in TAPS[self.width]:
            fb ^= (t >> (tap - 1)) & 1
        return ((t << 1) | fb) & self.mask

    def __call__(self, state: int) -> int | None:
        """Counts k with state = step^k(0), or None for the all-ones lockup state."""
        t = ~state & self.mask
        if t == 0:
            return None
        for j in range(self.m + 1):
            if t in self.giant:
                return (self.giant[t] - j) % self.period
            t = self.linear(t)
        raise ValueError("state is not on the counter sequence")


_DECODERS: dict[int, Decoder] = {}


def decode(name: str, raw: bytes | list[int]) -> int | None:
    """Value of one register from its bytes, least significant byte first."""
    _, count, width, offset, inverted = REGISTERS[name]
    if len(raw) != count:
        raise ValueError(f"{name} needs {count} bytes")
    value = int.from_bytes(bytes(raw), "little") & ((1 << width) - 1)
    if inverted:
        value ^= (1 << width) - 1
    if offset is None:
        return value
    if width not in _DECODERS:
        _DECODERS[width] = Decoder(width)
    k = _DECODERS[width](value)
    return None if k is None else k + offset


def decode_bank(bank: bytes | list[int]) -> dict[str, int | None]:
    """``bank`` holds the 16 bytes read from 0xE0-0xEF in order."""
    if len(bank) != 16:
        raise ValueError("the bank has 16 registers")
    return {name: decode(name, bank[first:first + count])
            for name, (first, count, *_) in REGISTERS.items()}
