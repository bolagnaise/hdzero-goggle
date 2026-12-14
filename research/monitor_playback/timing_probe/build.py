"""Place, route and fuse the diagnostic into the installed 18-input FPGA image."""
import argparse
import hashlib
import json
import pickle
import re
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path

from apycula.chipdb import wire2global

import design
import fabric
import imagepatch
from fusegen import FuseGen

HERE = Path(__file__).resolve().parent
SOURCE_SHA256 = "53e077eb20a86fd7061ad68d0eac4b2f621409d392136713980b50ab1a1171dd"


def permute_init(init, order):
    """INIT for a LUT whose logical input j is wired to physical input order[j]."""
    out = 0
    for row in range(16):
        logical = sum(((row >> order[j]) & 1) << j for j in range(len(order)))
        if (init >> logical) & 1:
            out |= 1 << row
    return out


class Builder:
    def __init__(self, fab, d):
        self.f, self.d, self.db = fab, d, fab.db
        self.place = {}    # cell -> (row, col, lut index)
        self.pins = {}     # cell -> [physical input index per logical input]
        self.routes = {}   # (net, sink) -> list of pips
        self.used_nodes = {}  # node -> net
        self.inject_pins = {}

    # ------------------------------------------------------------- placement
    def place_cells(self):
        d, f = self.d, self.f
        slices = defaultdict(list)
        for r, c, k, clock in f.free:
            slices[clock].append((r, c, k))
        groups = defaultdict(list)
        for cell in d.cells.values():
            if cell.clock:
                groups[(cell.clock, cell.ce)].append(cell.name)
        anchors = {"L5": (41, 46), "REF": (18, 55)}
        taken = set()
        for (clock, ce), names in sorted(groups.items(), key=lambda g: (g[0][0], str(g[0][1]))):
            pool = sorted((s for s in slices[clock] if s not in taken),
                          key=lambda s: (abs(s[0] - anchors[clock][0]) + abs(s[1] - anchors[clock][1]), s))
            need = (len(names) + 1) // 2
            if len(pool) < need:
                raise ValueError(f"Not enough {clock} slices for CE {ce}")
            lut_cells = sum(not d.cells[n].bypass for n in names)
            # Flip-flops whose LUT computes their input need an allowed LUT position.
            pool = [s for s in pool if not ({(s[0], s[1], 2 * s[2]), (s[0], s[1], 2 * s[2] + 1)}
                                            & f.forbidden_lut)] + \
                [s for s in pool if {(s[0], s[1], 2 * s[2]), (s[0], s[1], 2 * s[2] + 1)}
                 & f.forbidden_lut] if lut_cells else pool
            chosen = sorted(pool[:need], key=lambda s: (s[1], s[0], s[2]))
            taken.update(chosen)
            # Fill slots so that LUT-using flip-flops avoid forbidden LUT positions.
            slots = [(r, c, 2 * k + j) for r, c, k in chosen for j in (0, 1)]
            ok = [s for s in slots if s not in f.forbidden_lut]
            bad = [s for s in slots if s in f.forbidden_lut]
            ordered = sorted(names, key=lambda n: d.cells[n].bypass)
            if sum(not d.cells[n].bypass for n in names) > len(ok):
                raise ValueError(f"Too few usable LUT positions for CE {ce}")
            for name in ordered:
                slot = ok.pop(0) if not d.cells[name].bypass or not bad else bad.pop(0)
                self.place[name] = slot
        self.slice_use = taken
        # Combinational LUTs go into the remaining LUT positions of any free slice,
        # including the LUT beside a flip-flop that takes its input on SEL.
        spare = []
        for r, c, k, clock in f.free:
            if (r, c, k) in taken:
                used = {pos for name, pos in self.place.items()
                        if pos[:2] == (r, c) and not d.cells[name].bypass}
                spare += [(r, c, i) for i in (2 * k, 2 * k + 1) if (r, c, i) not in used]
            else:
                spare += [(r, c, 2 * k), (r, c, 2 * k + 1)]
        spare = [s for s in spare if 2 <= s[0] <= 55 and 28 <= s[1] <= 56 and s not in f.forbidden_lut]
        comb = [c for c in d.cells.values() if not c.clock]
        # Place in dependency order: inputs before consumers, so a centroid exists.
        sinks = defaultdict(list)
        for cell in d.cells.values():
            for i in cell.inputs:
                sinks[i].append(cell.name)
        def where(net):
            if net.startswith("stock:"):
                return fabric.rc(net[6:])
            if net in self.place:
                return self.place[net][:2]
            return None
        pending = list(comb)
        for _ in range(4):
            left = []
            for cell in pending:
                pts = [p for p in (where(i) for i in cell.inputs) if p]
                pts += [p for p in (where(s) for s in sinks[cell.name]) if p]
                if cell.name.startswith("inj"):
                    pts.append(fabric.rc(design.INJECT_HINT[int(cell.name[3:])][0]))
                if not pts:
                    left.append(cell)
                    continue
                cr = sum(p[0] for p in pts) / len(pts)
                cc = sum(p[1] for p in pts) / len(pts)
                best = min(spare, key=lambda s: (abs(s[0] - cr) + abs(s[1] - cc), s))
                spare.remove(best)
                self.place[cell.name] = best
            pending = left
        if pending:
            raise ValueError(f"Unplaced: {[c.name for c in pending]}")

    # --------------------------------------------------------------- routing
    def node(self, row, col, wire):
        return wire2global(row, col, self.db, wire)

    def out_node(self, name):
        r, c, i = self.place[name]
        return self.node(r, c, f"{'Q' if self.d.cells[name].clock else 'F'}{i}")

    def net_sources(self, net):
        if net.startswith("stock:"):
            return set(self.f.sources_of(net[6:]))
        return {self.out_node(net)}

    def connect(self, net, targets, allow_target=False):
        trees = self.net_tree.setdefault(net, set(self.net_sources(net)))
        blocked = {n for n, owner in self.used_nodes.items() if owner != net}
        best = None
        for t in targets:
            if t in blocked:
                continue
            path = self.f.route(trees, t, blocked, allow_target)
            if path is not None and (best is None or len(path) < len(best[1])):
                best = (t, path)
        if best is None:
            return None
        t, path = best
        for pip in path:
            dnode = self.node(pip[0], pip[1], pip[2])
            self.used_nodes[dnode] = net
            trees.add(dnode)
        return best

    def route_all(self):
        self.net_tree = {}
        d = self.d
        # Existing wires that already carry a stock net may be branched from by
        # that net only; another net must not take over their (unfused) muxes.
        for cell in d.cells.values():
            for net in cell.inputs + ([cell.ce] if cell.ce else []):
                if net.startswith("stock:"):
                    for node in self.net_sources(net):
                        self.used_nodes.setdefault(node, net)
        # Reserve all of my input pins so other nets do not run through them.
        for name, (r, c, i) in self.place.items():
            for p in ("A", "B", "C", "D", "SEL"):
                self.used_nodes[self.node(r, c, f"{p}{i}")] = ("pin", name)
        failures = []
        for cell in d.cells.values():
            r, c, i = self.place[cell.name]
            free_pins = [4] if cell.bypass else [p for p in range(4)]
            chosen = []
            for net in cell.inputs:
                targets = []
                for p in free_pins:
                    t = self.node(r, c, f"{('A', 'B', 'C', 'D', 'SEL')[p]}{i}")
                    targets.append(t)
                for t in targets:
                    self.used_nodes.pop(t, None)
                res = self.connect(net, targets)
                for t in targets:
                    if res is None or t != res[0]:
                        self.used_nodes.setdefault(t, ("pin", cell.name))
                if res is None:
                    failures.append((cell.name, net))
                    chosen.append(None)
                    continue
                self.used_nodes[res[0]] = net
                p = targets.index(res[0])
                chosen.append(free_pins[p])
                free_pins.pop(p)
                self.routes[(net, cell.name)] = res[1]
            self.pins[cell.name] = chosen
            if cell.ce:
                t = self.node(r, c, f"CE{i // 2}")
                if self.used_nodes.get(t) not in (None, cell.ce):
                    if self.used_nodes[t] != cell.ce:
                        failures.append((cell.name, "CE conflict"))
                res = self.connect(cell.ce, [t]) if self.used_nodes.get(t) != cell.ce else (t, [])
                if res is None:
                    failures.append((cell.name, cell.ce))
                else:
                    self.used_nodes[t] = cell.ce
                    self.routes[(cell.ce, f"{cell.name}.CE")] = res[1]
        for b, (lut, pin, _) in design.INJECT.items():
            r, c = fabric.rc(lut)
            idx = int(lut.rsplit("_", 1)[1])
            t = self.node(r, c, f"{'ABCD'[pin]}{idx}")
            res = self.connect(f"inj{b}", [t], allow_target=True)
            if res is None:
                failures.append((lut, f"inj{b}"))
            else:
                self.used_nodes[t] = f"inj{b}"
                self.routes[(f"inj{b}", lut)] = res[1]
        return failures


def logic_scope(fab, raw):
    """Logic-tile types changed by the 18-input image, outside flash sector 0."""
    import tile_scope
    db = fab.db
    stock = tile_scope.stock_image(len(raw))
    changed = tile_scope.allowed_types(imagepatch.image_tiles(stock), fab.tiles)
    types = sorted(t for t in changed
                   if any(int(db.grid[r][c]) == t and "LUT0" in db[r, c].bels
                          for r in range(db.rows) for c in range(db.cols)))
    last_frame = (tile_scope.SECTOR - imagepatch.native.HEADER_BYTES) // imagepatch.native.FRAME_BYTES
    first_row = next(r for r in range(db.rows)
                     if imagepatch.native.tile_origin(db, r, 1)[1] > last_frame)
    ok = lambda r, c: r >= first_row and int(db.grid[r][c]) in types  # noqa: E731
    return {"types": types, "first_row": first_row, "ok": ok}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", type=Path, help="installed 18-input diagnostic image")
    ap.add_argument("netlist", type=Path, help="unpacked Verilog of that image")
    ap.add_argument("output", type=Path)
    ap.add_argument("--fabric-cache", type=Path)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--scope", choices=("all", "logic"), default="all",
                    help="logic: new fuses only in logic-tile types the 18-input image "
                         "already changed, and none in FPGA flash sector 0")
    ap.add_argument("--clock-branches", action="store_true",
                    help="switch on the L5 row branch (GT->GBO) for every L5 flip-flop's GB30")
    ap.add_argument("--balance", choices=("all", "unused", "none"), default="all",
                    help="unused: balance only with LUTs whose output nothing uses")
    args = ap.parse_args()
    import fuses as fusemod
    fusemod.Fuses.dead_only = args.balance == "unused"
    fusemod.Fuses.enable_branches = args.clock_branches

    raw = args.image.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Source image differs from the installed 18-input diagnostic")
    if args.fabric_cache and args.fabric_cache.exists():
        fab = pickle.loads(args.fabric_cache.read_bytes())
    else:
        fab = fabric.Fabric(raw, args.netlist)
        fab.build_graph()
        if args.fabric_cache:
            args.fabric_cache.write_bytes(pickle.dumps(fab))
    scope = None
    if args.scope == "logic":
        scope = logic_scope(fab, raw)
        fab.restrict(scope["ok"])
        print("scope: tile types", scope["types"], "tile rows >=", scope["first_row"] + 1,
              ";", len(fab.free), "free slices", flush=True)
    d = design.build()
    weights = [1.0] * 16
    for attempt in range(6):
        fab.class_weight = weights
        b = Builder(fab, d)
        b.place_cells()
        failures = b.route_all()
        if failures:
            print(f"attempt {attempt}: unrouted {failures}", flush=True)
            weights = [1.0 + (w - 1.0) * 0.5 for w in weights]
            continue
        plan = {"place": b.place, "pins": b.pins,
                "routes": [[net, sink, path] for (net, sink), path in b.routes.items()]}
        plan = json.loads(json.dumps(plan))
        fz = fusemod.Fuses(fab, d, plan)
        fz.build()
        if args.balance == "none":
            break
        net = fz.imbalance(fz.changes)
        supply = Counter()
        for key, bit, value, _, _ in fz.spare_rows():
            supply[(fz.classify(*key, *bit), value)] += 1
        ratio = []
        for k in range(16):
            for region in (True, False):
                need = net[(region, k)]
                have = supply[((region, k), 1 if need > 0 else 0)]
                if need:
                    ratio.append((abs(need) / max(have, 1), k))
        worst = max(ratio)
        print(f"attempt {attempt}: {sum(len(v) for v in fz.changes.values())} fuses, "
              f"worst need/spare {worst[0]:.2f} in word bit {worst[1]}", flush=True)
        if worst[0] <= 0.98:
            break
        load = {k: r for r, k in ratio}
        weights = [w * min(2.0, max(0.5, load.get(k, 0.5) / 0.75)) for k, w in enumerate(weights)]
    else:
        raise ValueError("Could not balance the frame-data histogram")
    balance = [] if args.balance == "none" else fz.balance()
    out, records = imagepatch.apply(raw, fz.changes)
    native = imagepatch.native
    frames = native.validate_geometry(raw)
    for rows in (() if args.balance == "none" else (fusemod.SPLIT_FRAME, frames)):
        for order in ("big", "little"):
            if native.fabric_histogram(out, rows, order) != native.fabric_histogram(raw, rows, order):
                raise ValueError(f"Frame-data histogram changed for {rows} rows, {order} words")
    args.output.write_bytes(out)
    plan.update({
        "source_sha256": SOURCE_SHA256,
        "candidate_sha256": hashlib.sha256(out).hexdigest(),
        "class_weight": weights,
        "inject": fz.notes,
        "balance_rows": balance,
        "fuses_changed": len(records),
        "balance": args.balance,
        "clock_branches": sorted(f"R{r + 1}C{c + 1} GBO{i}" for r, c, i in fz.branches),
        "scope": args.scope if scope is None else
        {"tile_types": scope["types"], "first_tile_row": scope["first_row"] + 1},
    })
    args.plan.write_text(json.dumps(plan, indent=1))
    print("wrote", args.output, plan["candidate_sha256"], len(records), "fuses,",
          len(balance), "for neutrality")


if __name__ == "__main__":
    main()
