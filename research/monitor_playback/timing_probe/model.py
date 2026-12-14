"""Shared stimulus, readout and decoding helpers for the diagnostic models."""
import sys as _sys
from pathlib import Path as _Path

import design

# The decoder lives beside the USB capture tool in ../route.
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "route"))

STOCK = {
    "c2": design.C2Q, "d3": design.D3Q,
    "data": design.DATA, "pointer": design.POINTER,
}
from timing_probe_bank import REGISTERS, decode, decode_bank  # noqa: E402,F401


def video_720p_scaled(h_total, h_active, h_start, v_total, v_active, v_start, d3_width, words):
    """Raster with C2 high on active pixels and a D3 pulse at the start of each frame."""
    frame = h_total * v_total

    def video(n):
        f, k = divmod(n, frame)
        line, x = divmod(k, h_total)
        active = v_start <= line < v_start + v_active and h_start <= x < h_start + h_active
        d3 = int(k < d3_width)
        return int(active), d3, words(f, line, x) if active else 0
    return video


def misr(words):
    """Reference for the hardware signature over one frame's C2-qualified words."""
    s = 0
    for w in words:
        fb = ((s >> 15) ^ (s >> 14) ^ (s >> 12) ^ (s >> 3)) & 1
        s = (((s << 1) | fb) ^ w) & 0xFFFF
    return s


def read_bank(logic, pointer_bits):
    """Combinational reply injections for registers 0xE0-0xEF, plus a control read."""
    out = []
    for reg in range(256):
        for bit, net in enumerate(pointer_bits):
            logic.ext[net] = (reg >> bit) & 1
        v = logic.values()
        out.append(sum(v[f"inj{b}"] << b for b in range(8)))
    return out
