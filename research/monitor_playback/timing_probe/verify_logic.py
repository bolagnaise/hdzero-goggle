"""Rebuild the diagnostic from the unpacked candidate and run the behaviour checks.

Truth tables, input wiring, clock enables and SEL inputs are read back from the
candidate netlist, not taken from the design, then simulated with two
independent clocks against the same scenarios as the design model.
"""
import argparse
import json
from pathlib import Path

import design
import logic_checks
from netparse import Netlist


def extract(candidate_v, plan):
    n = Netlist(candidate_v)
    d = design.build()
    place = {k: tuple(v) for k, v in plan["place"].items()}
    by_net = {}
    for name, (r, c, i) in place.items():
        by_net[f"R{r}C{c}_{'Q' if d.cells[name].clock else 'F'}{i}"] = name
    stock = {x[6:] for cell in d.cells.values() for x in cell.inputs + [cell.ce or ""]
             if x.startswith("stock:")}

    def logical(net):
        net = n.canon(net)
        if net in by_net:
            return by_net[net]
        if net in stock:
            return "stock:" + net
        if net in ("VCC", "VSS"):
            return net
        return None

    cells = {}
    for name, (r, c, i) in place.items():
        cell = d.cells[name]
        if cell.bypass:
            ins, init = [logical(f"R{r}C{c}_SEL{i}")], 0xAAAA
        else:
            lut = f"R{r}C{c}_LUT4_{i}"
            pins = n.cells[lut][1]
            init = n.init(lut)
            ins = []
            for k in range(4):
                depends = any(((init >> j) ^ (init >> (j ^ (1 << k)))) & 1 for j in range(16))
                if not depends:
                    ins.append("VSS")  # the truth table ignores this input
                    continue
                net = logical(pins[f"I{k}"])
                if net is None:
                    raise ValueError(f"{name} depends on unknown net {n.canon(pins[f'I{k}'])}")
                ins.append(net)
        ce = None
        if cell.clock:
            ff = n.cells[f"R{r}C{c}_DFFE_{i}"][1]
            ce = logical(ff.get("CE", "VCC"))
            if ce is None:
                raise ValueError(f"{name}: unknown clock enable")
            ce = None if ce == "VCC" else ce
        if None in ins:
            raise ValueError(f"{name}: unknown input")
        cells[name] = (ins, init, cell.clock, ce)
    cells["VCC"] = ([], 0xFFFF, None, None)
    cells["VSS"] = ([], 0x0000, None, None)
    return cells


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate_verilog", type=Path)
    ap.add_argument("plan", type=Path)
    a = ap.parse_args()
    cells = extract(a.candidate_verilog, json.loads(a.plan.read_text()))
    print(json.dumps(logic_checks.check_all(cells), indent=1, default=str))
