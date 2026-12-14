"""Check the 0x8D bit 1 override in trusted HDZ3581 netlists and saved captures."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

from analyze_route_capture import LIVE_DATA_PINS, summarize
from verify_route_replies import (
    DualBusModel, LCD_GATE, OUTPUT_ENABLE_BAR, SELECTOR, SettingsBus,
    assert_reply, load_model, netlist,
)

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
BIT = "R20C46_Q1"
MODE = "R20C40_Q2"
SWITCH = "R39C39_F6"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def input_map():
    mapping = {}
    for entry in json.loads((EVIDENCE / "run-metadata.json").read_text())["pin_map"]:
        cell = entry["stock_input_cell"]
        wire = cell.split("_")[0] + ("_F6" if cell.endswith("_A") else "_Q6")
        check(netlist.drivers[wire][:2] == ("IBUF", cell), f"Expected input-only {cell}")
        mapping[int(entry["register"], 16)] = wire
    check(sorted(mapping) == list(range(0xc0, 0xd2)) and len(set(mapping.values())) == 18,
          "Incomplete diagnostic pad map")
    return mapping


def replay(path, diagnostic):
    load_model(path, shift_link=True, fold_tied_inputs=True)
    check(BIT in netlist.regs, "Missing bit 1 in USB reply")
    netlist.outputs = [netlist.visit(n) for n in (*netlist.SELECTED_NETS, OUTPUT_ENABLE_BAR)]
    netlist.visit(MODE)
    pins = input_map()
    if diagnostic:
        check(set(pins.values()) <= netlist.leaves, "Missing raw inputs in diagnostic")
    counts = Counter()
    for clocks, restart in product((6, 8, 16), (False, True)):
        bus = SettingsBus(clocks)
        model = bus.model = DualBusModel((0, 0))

        def write_read(address, reg, data, route, mode):
            model.select(0)
            before = len(model.events)
            model.packet(address, reg, data, clocks)
            check(len(model.events) - before == int((address, reg) == (0x64, 0x8d)),
                  "Unexpected commit count")
            model.select(1)
            reply = bus.read(0x65, 0x8d, repeated_start=restart, cold_start=False)
            assert_reply({**reply, "value": reply["value"] & 0x13}, route)
            levels = dict(zip(model.order, model.state))
            check([levels[n] for n in (SELECTOR, BIT, LCD_GATE, MODE)] ==
                  [route & 1, route >> 1 & 1, route >> 4 & 1, mode],
                  f"Latch mismatch after {address:#x}:{reg:#x} = {data:#x}")
            counts["write_read_pairs"] += 1

        write_read(0x64, 0x8d, 0x02, 2, 1)
        write_read(0x64, 0x20, 0x30, 2, 0)
        write_read(0x65, 0x8d, 0, 2, 0)
        write_read(0x64, 0x20, 0x21, 2, 1)
        for index, value in enumerate((0, 2, 0x10, 0x12, 0x11, 0x13, 3, 1, 0)):
            write_read(0x64, 0x8d, value, value, 1)
            if diagnostic and clocks == 8 and restart and index < 2:
                for level in (0, 1):
                    model.extern.update(dict.fromkeys(pins.values(), level))
                    for pointer in sorted(pins):
                        assert_reply(bus.read(0x65, pointer, cold_start=False), level << 7)
                        counts["pad_reads"] += 1
                    assert_reply(bus.read(0x65, 0x8d, cold_start=False), value)
                    counts["route_rechecks"] += 1
    return dict(counts)


def lut(out):
    kind, cell, ports = netlist.drivers[out]
    check(kind == "LUT4", f"Expected LUT4 at {out}")
    inputs = [netlist.canon(ports[f"I{i}"]) for i in range(4)]
    return netlist.tables[cell], inputs


def decode_data(truth, inputs):
    """Fit a unique conditional override across all 16 rows, including B=0."""
    b = inputs.index(BIT)
    matches = []
    for forced, alternate, qualifier in product(range(4), repeat=3):
        if len({b, forced, alternate, qualifier}) != 4:
            continue
        for polarity in (0, 1):
            for row in range(16):
                use_alt = not (row >> b & 1) and (row >> qualifier & 1) == polarity
                target = alternate if use_alt else forced
                if (truth >> row & 1) != (row >> target & 1):
                    break
            else:
                matches.append((inputs[forced], inputs[alternate], inputs[qualifier], polarity))
    check(len(matches) == 1, f"Ambiguous data function {truth:#x} {inputs}")
    return matches[0]


def trace_bank():
    for q, ce, shift in ((BIT, "R20C51_F0", "R16C47_Q1"), (MODE, "R23C39_F7", "R16C47_Q0")):
        _, _, ports = netlist.drivers[q]
        truth, inputs = lut(netlist.canon(ports["D"]))
        check(netlist.canon(ports["CE"]) == ce and truth == 0xff00 and inputs[3] == shift,
              f"Unexpected payload path for {q}")

    loads = set()
    switches = {}
    for out, (kind, name, ports) in netlist.drivers.items():
        if kind == "LUT4":
            truth, inputs = lut(out)
            for i, net in enumerate(inputs):
                if net == BIT and any((truth >> j ^ truth >> (j ^ (1 << i))) & 1 for j in range(16)):
                    loads.add(out)
        if kind == "MUX2" and netlist.canon(ports["S0"]) == SWITCH:
            switches[out] = (netlist.canon(ports["I0"]), netlist.canon(ports["I1"]))
    check(len(switches) == 16, "Unexpected switch count")
    data = {a for a, _ in switches.values()}
    check(len(data) == 16 and loads == data | {SWITCH, "R14C54_F6", "R15C48_F7"},
          "Unexpected direct bit 1 LUT fanout")
    truth, inputs = lut(SWITCH)
    check(inputs[:2] == ["R39C39_LB61", BIT] and inputs[3] == MODE, "Shared selector changed")
    for row in range(16):
        check((truth >> row & 1) == ((row & 11) == 9), "Unexpected shared selector function")
    results = []
    for out, (first, second) in sorted(switches.items()):
        truth, inputs = lut(first)
        forced, alt, qualifier, active = decode_data(truth, inputs)
        check(netlist.drivers[forced][0].startswith("DFF"), "Expected registered override")
        di, q = out.replace("_OF", "_DI"), out.replace("_OF", "_Q")
        check(netlist.canon(di) == out, f"Missing connection to {di}")
        # Do not rewrite the SD flip-flop inputs in the unpacked Verilog.
        rendered = netlist.drivers[q][2]["D"]
        check(netlist.canon(rendered) == SWITCH, f"Review unpacker D input at {q}")
        results.append(dict(output=out, i0=first, i1=second, init=f"{truth:#06x}", inputs=inputs,
                            forced=forced, alternate=alt, qualifier=qualifier,
                            alternate_when=active, routed_di=di, rendered_d=rendered))
    check(len({x["forced"] for x in results}) == 16, "Duplicate forced register")
    return results


def receiver(path, public):
    """Verify specific 8051 instruction sequences, not a general firmware decoder."""
    code = path.read_bytes()
    delta = 0x466 if public else 0
    arg = 0x77a if public else 0x779
    base = 0x859 if public else 0x858
    writer = 0x7cb6 if public else 0x7846

    def at(offset, hex_bytes):
        check(code.startswith(bytes.fromhex(hex_bytes), offset), f"Unexpected code at {offset:#x}")

    at(0x61d2 + delta, f"e582 90{arg:04x} f0")
    at(0x61fd + delta, f"90{arg:04x} e0 ff")
    at(0x6276 + delta, "d007 ef 6026")  # POP R7, MOV A,R7, JZ zero path
    at(0x62e5 + delta, f"90{arg:04x} e0 900764 f0")
    writes = {}
    prefix = f"90{base:04x} 748d f0 e4 a3f0 90{base+2:04x}"
    for offset, value in ((0x5e0a, 16), (0x627b, 2), (0x62a1, 0)):
        payload = f"74{value:02x} f0 e4" if value else "f0"
        at(offset + delta, f"{prefix} {payload} a3f0 a3f0 a3f0 90{base+6:04x} f0 "
                           f"90{base+7:04x} f0 758264 12{writer:04x}")
        writes[hex(offset + delta)] = f"{value:#04x}"
    check([m.start() for m in re.finditer(re.escape(bytes.fromhex(prefix)), code)] ==
          [int(address, 16) for address in writes], "Unexpected immediate write sites")
    states = {}
    for offset, state in ((0x62f7, 0), (0x6312, 2), (0x632e, 1), (0x634a, 3)):
        set_state = f"74{state:02x}" if state else "e4"
        at(offset + 13 + delta, f"758201 12{0x61d2+delta:04x} 90075c {set_state} f0 02{0x5f26+delta:04x}")
        states[hex(offset + delta)] = state
    for offset in (0x63ae, 0x63ca):
        at(offset + 10 + delta, f"900764 e0 600b 90{arg-1:04x} e4 f0 758200 02{0x61d2+delta:04x} 22")
    if not public:
        # Source qualification branches and companion serial message on the bench MCU.
        for offset, test, yes, no in ((0x6535, 0x6366, 0x63ae, 0x63e6),
                                      (0x6559, 0x6366, 0x63ca, 0x6406),
                                      (0x657d, 0x6426, 0x642c, 0x6449),
                                      (0x659f, 0x648b, 0x6491, 0x64ae)):
            at(offset, f"12{test:04x} e582 6003 02{yes:04x} 02{no:04x}")
        at(0x6203, "600c 758200 c007 128d1c d007 800a 758201 c007 128d1c d007")
        at(0x8d1c, "e582 9008ab f0 9008ac 7402 f0 9008ad f0 9008ab e0 9008ae f0 "
                   "9008a2 7403 f0 9008ac 75f000 028c61")
        at(0x8c76, "75823c 12b0f8")
        at(0x8ce1, "9008a6 e0 f582 02b0f8")
        at(0xb11a, "200809 900fc0 e0 f599 d208 22")
    return dict(routine=hex(0x61d2+delta), writer=hex(writer), immediate_writes=writes,
                assert_before_state=states, clear_examples=[hex(i+delta) for i in (0x63ae, 0x63ca)])


def captures():
    report = {}
    for filename in ("route-20261214/sd-in-boot.json", "route-20261214/sd-out.json",
                     "timing-20261214/playback.json"):
        capture = json.loads((EVIDENCE / filename).read_text())
        stats = summarize(capture)
        rows = capture["route_state"]["samples"]
        changes = [(t, v) for i, (t, v) in enumerate(rows) if not i or v != rows[i-1][1]]
        check([v for t, v in changes] in ([16, 2], [16, 2, 0]), "Unexpected boot sequence")
        start = changes[1][0]
        end = changes[2][0] if len(changes) > 2 else None
        last_set = max(t for t, v in rows if v & 2)
        first = {}
        for pin in ("E4", "H4", "C2"):
            samples = capture["lanes"][pin]["samples"]
            first[pin] = next(t for t, v in samples if v == 128)
            check(start < first[pin] < last_set, f"{pin} outside observed override interval")
        rates = [stats["lane_high_fractions_30_to_45_seconds"][p] for p in LIVE_DATA_PINS]
        report[filename] = dict(first_set_s=start, first_clear_after_set_s=end,
                                last_set_s=last_set, set_samples=sum(bool(v & 2) for t, v in rows),
                                first_high_s=first, final_14_pad_high_range=[min(rates), max(rates)],
                                sustained_activity_bin_s=stats["sustained_live_pin_activity_onset_second"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("stock", "diagnostic", "physical_receiver", "public_receiver"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    report = {"receiver": {"bench": receiver(args.physical_receiver, False),
                           "public": receiver(args.public_receiver, True)},
              "latch": BIT, "mode_0x20_bit0": MODE, "shared_select": SWITCH,
              "captures": captures(), "models": {}}
    for label, path in (("stock", args.stock), ("diagnostic", args.diagnostic)):
        counts = replay(path, label == "diagnostic")
        bank = trace_bank()
        check(bank == report.setdefault("bank", bank), "Stock and diagnostic banks differ")
        report["models"][label] = {"verilog_sha256": sha256(path.read_bytes()).hexdigest(), **counts}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
