"""Trace every flip-flop clock through the unpacked netlists.

For a candidate image: each planned L5 flip-flop's CLK must resolve, through
the unpacked netlist's aliases, to the L5 source R31C28_F1; each REF
flip-flop's CLK must be an LB01 wire that a stock LB01-clocked flip-flop in the
same tile also uses. Every source flip-flop whose clock root changes is
listed; any such flip-flop with a live output fails the check.
"""
import argparse
import json
import sys
from pathlib import Path

import design
import fabric
from netparse import Netlist, live_nets


def ff_at(n, r, c, i):
    for name in (f"R{r}C{c}_DFFE_{i}", f"R{r}C{c}_DFF_{i}"):
        if name in n.cells:
            return name
    hits = [x for x in n.cells if x.startswith(f"R{r}C{c}_DFF") and x.endswith(f"_{i}")]
    return hits[0] if hits else None


def root(n, name):
    return n.chain(n.cells[name][1].get("CLK", "VCC"))[-1]


def trace(source_v, candidate_v, plan):
    src, cand = Netlist(source_v), Netlist(candidate_v)
    d = design.build()
    out = {"L5": 0, "REF": 0, "failures": []}
    probe = set()
    for cell, (r, c, i) in plan["place"].items():
        clock = d.cells[cell].clock
        if not clock:
            continue
        ff = ff_at(cand, r, c, i)
        probe.add(ff)
        if ff is None:
            out["failures"].append(f"{cell}: no flip-flop at R{r}C{c} {i}")
            continue
        got = root(cand, ff)
        if clock == "L5" and got != fabric.L5_CLOCK:
            out["failures"].append(f"{cell} ({ff}): clock root {got}")
        if clock == "REF":
            stock_users = [x for x, (k, p) in src.cells.items()
                           if k.startswith("DFF") and x.startswith(f"R{r}C{c}_")
                           and root(src, x) == got]
            if not got.endswith("_LB01") or not stock_users:
                out["failures"].append(f"{cell} ({ff}): clock root {got}, no stock user")
        out[clock] += 1
    live = live_nets(cand)
    changed = []
    for name, (kind, pins) in src.cells.items():
        if not kind.startswith("DFF") or name in probe or name not in cand.cells:
            continue
        a, b = root(src, name), root(cand, name)
        if a != b:
            q = cand.canon(cand.cells[name][1].get("Q", ""))
            changed.append({"ff": name, "before": a, "after": b, "q_live": q in live})
    out["source_ffs_with_new_clock"] = changed
    out["failures"] += [f"live stock flip-flop {x['ff']} now clocked by {x['after']}"
                        for x in changed if x["q_live"]]
    out["ok"] = not out["failures"]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source_verilog", type=Path)
    ap.add_argument("candidate_verilog", type=Path)
    ap.add_argument("plan", type=Path)
    a = ap.parse_args()
    res = trace(a.source_verilog, a.candidate_verilog, json.loads(a.plan.read_text()))
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
