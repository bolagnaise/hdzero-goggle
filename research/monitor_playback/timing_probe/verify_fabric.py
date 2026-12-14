"""Check an unpacked candidate against the plan and the unpacked source image.

Every placed cell must have the planned truth table, clock, enable and input
drivers; every reply injection must be wired as planned; and every other cell
of the source design must keep its kind, parameters and input drivers.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import design
import fabric
import imagepatch
from build import permute_init
from netparse import Netlist, live_nets

STOCK_L5_FLOP = "R52C46_DFFE_1"     # registers C2 (L5 clock)
STOCK_REF_FLOP = "R11C48_DFFE_4"    # I2C register pointer bit 0 (LB01 clock)


def cell_at(n, r, c, kind, i):
    name = f"R{r}C{c}_{kind}_{i}"
    if name not in n.cells:
        raise ValueError(f"{name} missing from candidate")
    return name, n.cells[name][1]


def verify(source_v, candidate_v, plan):
    src, cand = Netlist(source_v), Netlist(candidate_v)
    d = design.build()
    place = {k: tuple(v) for k, v in plan["place"].items()}

    def expected(net):
        if net.startswith("stock:"):
            return src.canon(net[6:])
        r, c, i = place[net]
        return f"R{r}C{c}_{'Q' if d.cells[net].clock else 'F'}{i}"

    clocks = {"L5": cand.canon(cand.cells[STOCK_L5_FLOP][1]["CLK"]),
              "REF": cand.canon(cand.cells[STOCK_REF_FLOP][1]["CLK"])}
    if clocks["L5"] != fabric.L5_CLOCK or not clocks["REF"].endswith("_LB01"):
        raise ValueError(f"Unexpected stock clocks {clocks}")
    # Global-clock columns that stock flip-flops show carrying the L5 clock.
    l5_columns = set()
    for name, (kind, pins) in cand.cells.items():
        if "CLK" in pins:
            ch = cand.chain(pins["CLK"])
            if ch[-1] == fabric.L5_CLOCK:
                for x in ch:
                    m = re.fullmatch(r"R(\d+)C(\d+)_GT(\d)0", x)
                    if m:
                        l5_columns.add((int(m[2]) - 1, int(m[1]) > 28, int(m[3])))
    db = imagepatch.chipdb()
    node_of = {}
    for key, (_, members) in db.nodes.items():
        for r0, c0, w in members:
            node_of[(r0, c0, w)] = key

    def clock_of(net):
        """Clock class of a CLK pin: L5 through a GB wire whose spine carries L5, else its net."""
        root = cand.canon(net)
        if root == fabric.L5_CLOCK:
            return "L5"
        m = re.fullmatch(r"R(\d+)C(\d+)_(GB\d0|GBO\d)", root)
        if m:
            node = node_of.get((int(m[1]) - 1, int(m[2]) - 1, m[3]), "")
            g = re.fullmatch(r"X(\d+)Y(\d+)/GBO(\d)", node)
            if g and (int(g[1]), int(g[2]) >= 28, int(g[3])) in l5_columns:
                return "L5"
        if root.endswith("_LB01"):
            return "REF"
        return root
    mine = set()
    for name, (r, c, i) in place.items():
        cell = d.cells[name]
        if cell.bypass:
            sources = {"D": cand.canon(f"R{r}C{c}_SEL{i}")}
        else:
            lut, pins = cell_at(cand, r, c, "LUT4", i)
            mine.add(lut)
            want = permute_init(cell.init, plan["pins"][name])
            if cand.init(lut) != want:
                raise ValueError(f"{name}: INIT {cand.init(lut):#06x}, expected {want:#06x}")
            for j, net in enumerate(cell.inputs):
                got = cand.canon(pins[f"I{plan['pins'][name][j]}"])
                if got != expected(net):
                    raise ValueError(f"{name} input {net}: driven by {got}")
        if cell.clock:
            ff, pins = cell_at(cand, r, c, "DFFE", i)
            mine.add(ff)
            if clock_of(pins["CLK"]) != cell.clock:
                raise ValueError(f"{name}: clock {cand.canon(pins['CLK'])}")
            want_ce = expected(cell.ce) if cell.ce else "VCC"
            if cand.canon(pins.get("CE", "VCC")) != want_ce:
                raise ValueError(f"{name}: CE {cand.canon(pins.get('CE', 'VCC'))}, expected {want_ce}")
            d_src = cand.canon(pins["D"])
            want_d = expected(cell.inputs[0]) if cell.bypass else f"R{r}C{c}_F{i}"
            if d_src != want_d:
                raise ValueError(f"{name}: D {d_src}, expected {want_d}")
            if any(k in pins for k in ("RESET", "SET", "CLEAR", "PRESET")):
                raise ValueError(f"{name}: unexpected set/reset")
    injected = {}
    for b, (lut, pin, forced) in design.INJECT.items():
        kind, pins = cand.cells[lut]
        got = cand.canon(pins[f"I{pin}"])
        if got != expected(f"inj{b}"):
            raise ValueError(f"{lut} I{pin} driven by {got}")
        old = src.init(lut)
        want = sum(((forced if (row >> pin) & 1 else (old >> row) & 1) << row) for row in range(16))
        if cand.init(lut) != want:
            raise ValueError(f"{lut}: INIT {cand.init(lut):#06x}")
        injected[lut] = pin
    # Neutrality rows: LUTs whose changed truth-table rows can never be selected
    # (an input tied to VCC is 0 or one tied to VSS is 1), or whose output
    # nothing in the candidate uses.
    consumers = live_nets(cand)
    balanced = {}
    for name in {row[0] for row in plan["balance_rows"]}:
        kind, pins = src.cells[name]
        nets = [src.canon(pins[f"I{i}"]) for i in range(4)]
        # A LUT cleared to all ones has no fuses left and is not rendered.
        old, new = src.init(name), cand.init(name) if name in cand.cells else 0xFFFF
        rows = [r for r in range(16) if ((old ^ new) >> r) & 1]
        dead = src.canon(pins["F"]) not in consumers
        for r in rows:
            fixed_low = any(nets[i] == "VCC" and not (r >> i) & 1 for i in range(4)) or \
                any(nets[i] in ("VSS", "GND") and (r >> i) & 1 for i in range(4))
            if not (fixed_low or dead):
                raise ValueError(f"{name} row {r} changed but can be selected")
        balanced[name] = "unused output" if dead else "unreachable rows"
    # Output nets of unused-output neutrality LUTs that were cleared to all ones.
    cleared = {src.canon(src.cells[name][1]["F"]): name for name, why in balanced.items()
               if why == "unused output" and name not in cand.cells}
    # Every source cell keeps its kind, parameters and drivers. A source cell
    # at a slot this patch uses must have been an unused placeholder.
    changed = []
    src_live = live_nets(src)
    tolerated = Counter()

    def unused(n, live, name, pins):
        """A cell whose outputs nothing live uses (placeholders, dead logic)."""
        outs = [n.canon(v) for p, v in pins.items() if p in ("F", "Q", "O", "OF")]
        return bool(outs) and not any(o in live for o in outs)

    def unused(n, live, name, pins):
        """Logic or a flip-flop whose outputs nothing live uses (placeholders, dead logic)."""
        if not (n.cells[name][0] in ("LUT4", "MUX2") or n.cells[name][0].startswith("DFF")):
            return False
        outs = [n.canon(v) for p, v in pins.items() if p in ("F", "Q", "O", "OF")]
        return bool(outs) and not any(o in live for o in outs)

    def differences(name, kind, pins):
        if name not in cand.cells:
            return [] if balanced.get(name) == "unused output" else ["missing"]
        ckind, cpins = cand.cells[name]
        if ckind != kind:
            return [f"kind {kind}->{ckind}"]
        out = []
        if name not in injected and name not in balanced and src.params.get(name) != cand.params.get(name):
            out.append("params")
        for p, v in pins.items():
            if p in ("F", "Q", "O", "OF", "COUT", "SUM", "DO"):
                continue
            if name in injected and p == f"I{injected[name]}":
                continue
            before, after = src.canon(v), cand.canon(cpins.get(p, "VCC"))
            if after == "VCC" and cleared.get(before):
                continue  # input from a neutrality LUT now all ones, which the unpacker omits
            if before != after:
                out.append(f"{p}: {before} -> {after}")
        return out

    for name, (kind, pins) in src.cells.items():
        if name in mine:
            if src.canon(pins.get("CLK", "VCC")) != "VCC" if kind.startswith("DFF") else True:
                raise ValueError(f"{name} was in use in the source image")
            continue
        diff = differences(name, kind, pins)
        if not diff:
            continue
        if name not in injected and name not in balanced and unused(src, src_live, name, pins) and (
                name not in cand.cells or unused(cand, consumers, name, cand.cells[name][1])):
            tolerated[kind] += 1
            continue
        changed += [(name, x) for x in diff]
    extra = [name for name in cand.cells if name not in src.cells and name not in mine]
    if changed or extra:
        raise ValueError(f"Source design changed: {changed[:20]} ({len(changed)}); new cells {extra[:20]}")
    return {
        "placed_cells": len(place),
        "candidate_cells_checked": len(mine),
        "source_cells_checked": len(src.cells) - len([n for n in src.cells if n in mine]),
        "reply_injections": len(injected),
        "unused_cells_with_differences": dict(sorted(tolerated.items())),
        "neutrality_luts": dict(sorted(Counter(balanced.values()).items())),
        "clock_nets": clocks,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source_verilog", type=Path)
    ap.add_argument("candidate_verilog", type=Path)
    ap.add_argument("plan", type=Path)
    a = ap.parse_args()
    print(json.dumps(verify(a.source_verilog, a.candidate_verilog, json.loads(a.plan.read_text())), indent=2))
