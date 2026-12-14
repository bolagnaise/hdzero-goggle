"""Parse an Apicula-unpacked GW2A netlist into cells, aliases and parameters."""
import re
from collections import defaultdict
from pathlib import Path

CELL_RE = re.compile(r"^(\w+) (\w+) \(\n(.*?)^\);", re.M | re.S)
PIN_RE = re.compile(r"\.(\w+)\((`?\w+)\)")


class Netlist:
    def __init__(self, path):
        text = Path(path).read_text()
        self.macros = {d: s.lstrip("`") for d, s in
                       re.findall(r"^`define (\w+) (`?\w+)\s*$", text, re.M)}
        # Apicula can place a macro reference on either side of an assignment.
        self.aliases = dict(self.macros)
        for dst, src in re.findall(r"^assign (`?\w+) = (`?\w+);", text, re.M):
            dst, src = self.expand(dst), self.expand(src)
            if dst != src:
                self.aliases[dst] = src
        self.params = {}
        for name, key, value in re.findall(r"^defparam (\w+)\.(\w+) = ([^;]+);", text, re.M):
            self.params.setdefault(name, {})[key] = value.strip()
        self.cells = {}
        for kind, name, body in CELL_RE.findall(text):
            self.cells[name] = (kind, {k: self.expand(v) for k, v in PIN_RE.findall(body)})
        self.drivers = {}
        for name, (kind, pins) in self.cells.items():
            for pin in ("F", "Q", "O", "OF", "COUT", "SUM", "DO"):
                if pin in pins:
                    self.drivers[pins[pin]] = name
        self.fanout = defaultdict(list)
        for dst, src in self.aliases.items():
            self.fanout[src].append(dst)

    def expand(self, net):
        net = net.lstrip("`")
        seen = set()
        while net in self.macros and net not in seen:
            seen.add(net)
            net = self.macros[net]
        return net

    def chain(self, net):
        out = [net]
        while out[-1] in self.aliases and self.aliases[out[-1]] not in out:
            out.append(self.aliases[out[-1]])
        return out

    def canon(self, net):
        return self.chain(net)[-1]

    def init(self, cell, key="INIT"):
        return int(self.params[cell][key].split("'h")[1], 16)


def live_nets(n):
    """Nets that can reach a clocked flip-flop, I/O, memory or other hard block.

    LUTs and wide-function muxes pass liveness back only to the inputs their
    truth table depends on; flip-flops without a clock are placeholders.
    """
    by_output = {}
    roots = []
    for name, (kind, pins) in n.cells.items():
        if kind == "LUT4":
            init = n.init(name) if name in n.params else 0xFFFF
            deps = [n.canon(pins[f"I{i}"]) for i in range(4)
                    if any(((init >> j) ^ (init >> (j ^ (1 << i)))) & 1 for j in range(16))]
            by_output[n.canon(pins["F"])] = deps
        elif kind == "MUX2":
            by_output[n.canon(pins["O"])] = [n.canon(pins[p]) for p in ("I0", "I1", "S0")]
        elif kind.startswith("DFF"):
            if n.canon(pins.get("CLK", "VCC")) != "VCC":
                roots += [n.canon(v) for p, v in pins.items() if p != "Q"]
        else:
            roots += [n.canon(v) for p, v in pins.items()
                      if p not in ("F", "Q", "O", "OF", "COUT", "SUM", "DO")]
    live, todo = set(), list(roots)
    while todo:
        net = todo.pop()
        if net in live:
            continue
        live.add(net)
        todo += by_output.get(net, ())
    return live
