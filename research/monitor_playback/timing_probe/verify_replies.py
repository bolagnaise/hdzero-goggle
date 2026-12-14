"""Replay USB register reads on the unpacked candidate.

Uses the same single-clock replay of the monitor's I2C slave as the 18-input
image's checks. It confirms that every register outside 0xE0-0xEF still gives
its source reply (0xFF now 0x2D or 0x2E, lanes still follow the video inputs), and that
0xE0-0xEF return the bits held in the diagnostic's readout flip-flops.
"""
import argparse
import json
import random
import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELECTOR = HERE.parent / "recovery/selector-register-2026-12-09"
sys.path.insert(0, str(SELECTOR))
sys.path.insert(0, str(SELECTOR / "usb-video-readback/multilane"))

import design  # noqa: E402
from replay_usb_settings import SettingsBus, load_model, netlist  # noqa: E402
import verify_lane_replies as lanes  # noqa: E402

DEVICE = 0x65
VERSION = design.REPLY_VERSION


def readout_nets(plan):
    """Q nets of the flip-flops each bank register bit reads, from the design."""
    d = design.build()
    out = {}
    if not design.INJECT:  # variants D and T: the bank is not wired to the replies
        return out
    for reg, bits in getattr(d, "readout", {}).items():  # variant T has no bank
        for b, net in enumerate(bits):
            r, c, i = plan["place"][net]
            out[(0xE0 + reg, b)] = f"R{r}C{c}_Q{i}"
    return out


def verify(candidate_v, stock_scan, plan):
    baseline = json.loads(stock_scan.read_text())
    stock = {int(a, 16): int(v, 16) for a, v in baseline["cold_nonzero_replies"].items()}
    pins = lanes.input_buffers()
    load_model(candidate_v, shift_link=True, fold_tied_inputs=True)
    nets = readout_nets(plan)
    bus = SettingsBus(8)
    model = bus.model
    missing = [n for n in nets.values() if n not in model.order]
    if missing:
        raise ValueError(f"Readout flip-flops not in the reply logic: {missing[:8]}")

    def expected(pointer, pattern, state):
        if 0xE0 <= pointer <= 0xEF:
            return sum(state[nets[(pointer, b)]] << b for b in range(8) if (pointer, b) in nets)
        if lanes.BASE_REGISTER <= pointer <= lanes.LAST_REGISTER:
            return ((pattern >> (pointer - lanes.BASE_REGISTER)) & 1) << 7
        if pointer == 0xFE:
            return 0x80 | (((pattern >> lanes.D2) & 1) << 3)
        if pointer == 0xFF:
            return VERSION
        return stock.get(pointer, 0)

    def read(pointer, pattern, restart=True, cold=True):
        model.extern.update((pin, (pattern >> bit) & 1) for bit, pin in enumerate(pins))
        observed = bus.read(DEVICE, pointer, repeated_start=restart, cold_start=cold)
        state = dict(zip(model.order, model.state))
        want = expected(pointer, pattern, state)
        if observed != {"acks": lanes.ACKS, "value": want}:
            raise ValueError(f"Read {pointer:#04x} pattern {pattern:#07x}: expected {want:#04x}, got {observed}")
        return observed["value"]

    hi = (1 << len(pins)) - 1
    reads = 0
    for pattern in (0, hi):
        for pointer in range(256):
            read(pointer, pattern)
            reads += 1
    for bit in range(len(pins)):
        for pointer in range(lanes.BASE_REGISTER, lanes.LAST_REGISTER + 1):
            read(pointer, 1 << bit, cold=False)
            reads += 1
    # Readout flip-flops holding random values, including all-zero and all-one.
    rng = random.Random(0x2D)
    patterns = [0, 1] + [None] * 6
    seen_ones = 0
    for fill in patterns:
        for net in set(nets.values()):
            model.saved[net] = fill if fill is not None else rng.randrange(2)
        for pointer in range(0xE0, 0xF0):
            for restart in (True, False):
                seen_ones += bin(read(pointer, rng.randrange(hi + 1), restart)).count("1")
                reads += 1
    for net in set(nets.values()):
        model.saved[net] = 0
    if nets and not seen_ones:
        raise ValueError("No readout bit was ever 1")
    for ticks in (6, 8, 16):
        for restart in (False, True):
            tbus = SettingsBus(ticks)
            for pointer in (0xFE, 0xE0, 0xFF, 0xC0, 0x8D, 0xEF, 0xD1, 0xFF):
                model2 = tbus.model
                model2.extern.update((pin, 1) for pin in pins)
                obs = tbus.read(DEVICE, pointer, repeated_start=restart, cold_start=False)
                state = dict(zip(model2.order, model2.state))
                want = expected(pointer, hi, state)
                if obs != {"acks": lanes.ACKS, "value": want}:
                    raise ValueError(f"{ticks}-clock read {pointer:#04x}: {obs}, expected {want:#04x}")
                reads += 1
    return {
        "candidate_verilog_sha256": sha256(candidate_v.read_bytes()).hexdigest(),
        "reads": reads,
        "version_reply": f"{VERSION:#04x}",
        "bank": "0xe0-0xef follow the readout flip-flops; every other register matches the source",
        "readout_one_bits_seen": seen_ones,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate_verilog", type=Path)
    ap.add_argument("stock_register_scan", type=Path)
    ap.add_argument("plan", type=Path)
    a = ap.parse_args()
    print(json.dumps(verify(a.candidate_verilog, a.stock_register_scan, json.loads(a.plan.read_text())), indent=2))
