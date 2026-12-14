"""Replay the stock HDZ3581 FPGA register cone with modeled I2C inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import re


def parse(path):
    text = path.read_text()
    aliases = dict(re.findall(r"^assign (\w+) = (`?\w+);", text, re.M))
    aliases.update(re.findall(r"^`define (\w+) (`?\w+)\s*$", text, re.M))
    tables = {
        name: int(value, 16)
        for name, value in re.findall(r"defparam (\w+)\.INIT = 16'h(\w+)", text)
    }
    drivers = {}
    for kind, cell, body in re.findall(
        r"^(\w+) (\w+) \(\n(.*?)^\);", text, re.M | re.S
    ):
        pins = dict(re.findall(r"\.(\w+)\((`?\w+)\)", body))
        for pin in ("F", "Q", "O", "DO", "OF", "COUT"):
            if pin in pins:
                drivers[pins[pin]] = (kind, cell, pins)
    return aliases, tables, drivers


SELECTED_NETS = ["R20C51_F0", "R14C49_Q2", "R14C43_Q4", "R24C56_B0"]
func = {}
regs = {}
leaves = set()


def canon(n):
    while n.lstrip("`") in aliases:
        n = aliases[n.lstrip("`")]
    return n


def visit(n):
    n = canon(n)
    if n in ("VSS", "VCC"):
        return n
    if n in func or n in regs or n in leaves:
        return n
    if n not in drivers:
        leaves.add(n)
        return n
    kind, cell, pins = drivers[n]
    if kind == "LUT4":
        value = tables[cell]
        func[n] = None
        active = tuple(
            visit(pins[f"I{i}"])
            if any(((value >> j) ^ (value >> (j ^ (1 << i)))) & 1 for j in range(16))
            else "VSS"
            for i in range(4)
        )
        func[n] = (value, active)
    elif kind in (
        "DFFCE",
        "DFFPE",
        "DFFSE",
        "DFFRE",
        "DFF",
        "DFFE",
        "DFFC",
        "DFFP",
        "DFFS",
        "DFFR",
    ):
        regs[n] = None
        regs[n] = (
            kind,
            visit(pins["D"]),
            visit(pins.get("CE", "VCC")),
            tuple(
                (k, visit(pins[k]))
                for k in ("RESET", "SET", "CLEAR", "PRESET")
                if k in pins
            ),
        )
    else:
        leaves.add(n)
    return n


# The unpacked netlist does not render these two I/O aliases, the source
# for the LB01 clock or the LB71 branches. Assign them explicitly for replay.
PINS = ("R24C56_F0", "R24C56_Q0")
EXTRAS = ("R20C46_LB71", "R20C48_LB71")


class Model:
    def __init__(self, extras, swap=False):
        self.saved = {n: int(kind == "DFFPE") for n, (kind, _, _, _) in regs.items()}
        self.extern = {"VCC": 1, "VSS": 0, **{n: 0 for n in leaves}}
        self.extern.update(zip(EXTRAS, extras))
        self.sda, self.scl = PINS[::-1] if swap else PINS
        self.events = []
        self.ack_levels = []
        self.t = 0
        self.label = None
        self.order = list(regs)
        code = ["def step(state, extern):"]
        for idx, net in enumerate(self.order):
            code.append(f"    {net} = state[{idx}]")
        for net in sorted(self.extern):
            code.append(f"    {net} = extern[{net!r}]")
        seen = set()

        def emit(node):
            if node in seen or node not in func:
                return
            seen.add(node)
            value, parents = func[node]
            for parent in parents:
                emit(parent)
            inputs = (
                " + ".join(f"({n} << {i})" for i, n in enumerate(parents) if n != "VSS")
                or "0"
            )
            code.append(f"    {node} = ({value} >> ({inputs})) & 1")

        for net in outputs:
            emit(net)
        for kind, d, en, resets in regs.values():
            for node in (d, en, *[n for _, n in resets]):
                emit(node)
        code.append("    nxt = (")
        for net, (kind, d, en, resets) in regs.items():
            expr = f"{d} if {en} else {net}"
            if resets:
                pins = " or ".join(n for k, n in resets)
                expr = f"{int(kind == 'DFFPE')} if ({pins}) else ({expr})"
            code.append("        (" + expr + "),")
        code.append("    )")
        code.append("    return nxt,(" + ",".join(outputs) + ")")
        env = {}
        self.code = "\n".join(code)
        exec(self.code, env)
        self.step = env["step"]
        self.reset()

    def reset(self):
        self.state = tuple(self.saved[name] for name in self.order)
        self.events.clear()
        self.ack_levels.clear()
        self.drive = False
        self.t = 0

    def tick(self, sda, scl, label, clocks=8):
        self.extern[self.scl] = scl
        for i in range(clocks):
            # Open-drain bus: controller releases SDA when transmitting 1
            # or during the ACK. Include FPGA pull-down from the last tick.
            self.extern[self.sda] = int(sda and not getattr(self, "drive", False))
            self.state, replay = self.step(self.state, self.extern)
            commit, sel, gate, oenable = replay
            self.drive = not oenable
            if commit:
                self.events.append((self.t, label, sel, gate))
            if i == clocks - 1 and scl:
                self.ack_levels.append((label, self.extern[self.sda]))
            self.t += 1

    def packet(self, device, reg, data, clocks=8):
        self.tick(1, 1, "idle", 48)
        self.tick(0, 1, "start", clocks)
        for tag, value in [("address", device << 1), ("register", reg), ("data", data)]:
            for shift in reversed(range(8)):
                b = value >> shift & 1
                self.tick(b, 0, (tag, shift, "lo"), clocks)
                self.tick(b, 1, (tag, shift, "hi"), clocks)
            self.tick(1, 0, (tag, "ACK", "lo"), clocks)
            self.tick(1, 1, (tag, "ACK", "hi"), clocks)
        self.tick(0, 0, "stop0")
        self.tick(0, 1, "stop1")
        self.tick(1, 1, "stop2", 16)
        self.tick(1, 1, "stop3")


def test_model():
    assert len(regs) == 52 and len(func) == 85
    assert set(leaves) - set(PINS) - set(EXTRAS) == {
        net for net in leaves if net.endswith("_LB11")
    }
    model = Model((0, 0))

    def transaction(address, register, value, *, reset=True, clocks=8, model=model):
        if reset:
            model.reset()
        events_before = len(model.events)
        model.packet(address, register, value, clocks)
        acks = [
            not value
            for label, value in model.ack_levels
            if isinstance(label, tuple) and label[1] == "ACK"
        ][-3:]
        end = dict(zip(model.order, model.state))
        return (
            acks,
            len(model.events) - events_before,
            end["R14C49_Q2"],
            end["R14C43_Q4"],
        )

    addresses = [a for a in range(128) if transaction(a, 0x20, 0)[0][0]]
    assert addresses == [0x64, 0x74]
    registers = {}
    for addr in addresses:
        registers[f"0x{addr:02x}"] = [
            r for r in range(256) if transaction(addr, r, 0)[1]
        ]
        assert registers[f"0x{addr:02x}"] == [0x8D, 0xCD]

    for address in addresses:
        for register in (0x8D, 0xCD):
            for value in range(256):
                acks, commits, selector, gate = transaction(address, register, value)
                assert acks == [True] * 3 and commits == 1
                assert (selector, gate) == (value & 1, (value >> 4) & 1), (
                    address,
                    register,
                    value,
                )
    for clocks in (4, 5, 7, 16):
        for value in (0x00, 0x01, 0x10, 0x11):
            assert transaction(0x64, 0x8D, value, clocks=clocks)[1:] == (
                1,
                value & 1,
                (value >> 4) & 1,
            )
    consecutive = [
        (0x64, 0x8D, 0x10, 1, 0, 1),
        (0x64, 0x8D, 0x00, 1, 0, 0),
        (0x64, 0x8D, 0x01, 1, 1, 0),
        (0x64, 0x20, 0x00, 0, 1, 0),
        (0x65, 0x8D, 0x10, 0, 1, 0),
        (0x64, 0x8D, 0x02, 1, 0, 0),
    ]
    model.reset()
    for address, register, value, *expected in consecutive:
        assert transaction(address, register, value, reset=False)[1:] == tuple(expected)
    for extras in ((1, 0), (0, 1), (1, 1)):
        other = Model(extras)
        ack, count, sel, gate = transaction(0x64, 0x8D, 0x11, model=other)
        assert (count, sel, gate) == (0, 0, 1)
    assert transaction(0x64, 0x8D, 0x11, model=Model((0, 0), swap=True))[1] == 0
    return {
        "address_sweep_ack": addresses,
        "register_sweep_commits": registers,
        "every_data_value_checked": 1024,
        "consecutive_positive_negative_and_restore_commands": consecutive,
        "cone": {
            "lookup_tables": len(func),
            "flip_flops": len(regs),
            "unresolved_nets": sorted(leaves),
        },
        "assumptions": {
            "SDA": PINS[0],
            "SCL": PINS[1],
            "clock": "shared sampling clock",
            "reset": "inactive",
            "longwire_inputs": dict.fromkeys(EXTRAS, 0),
        },
        "observed_mapping": {"data_bit_0": "R14C49_Q2", "data_bit_4": "R14C43_Q4"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unpacked_verilog", type=Path)
    args = parser.parse_args()
    global aliases, tables, drivers, outputs
    aliases, tables, drivers = parse(args.unpacked_verilog)
    outputs = [visit(net) for net in SELECTED_NETS]
    result = test_model()
    result["unpacked_verilog_sha256"] = hashlib.sha256(
        args.unpacked_verilog.read_bytes()
    ).hexdigest()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
