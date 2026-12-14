"""Free resources and routing graph of the installed HDZ3581 FPGA image."""
import heapq
import json
import re
from collections import defaultdict

from apycula.chipdb import wire2global

import imagepatch
from netparse import Netlist

L5_CLOCK = "R31C28_F1"
OUTPUT_PINS = ("F", "Q", "O", "OF", "COUT", "SUM", "DO")
ROUTABLE = re.compile(r"(?:[NESW]\d{3}|[NESW]{2}\d{2}|X0[1-8]|[ABCD][0-7]|CE[0-2]|LSR[0-2]|SEL[0-7])")


def rc(net):
    m = re.match(r"R(\d+)C(\d+)_", net)
    return (int(m[1]), int(m[2])) if m else None


class Fabric:
    def __init__(self, raw, netlist_path, region=(2, 55, 28, 56)):
        self.raw = raw
        self.db = imagepatch.chipdb()
        self.tiles = imagepatch.image_tiles(raw)
        self.n = Netlist(netlist_path)
        self.region = region
        self._roots()
        self._slices()

    # ----------------------------------------------------------------- usage
    def _roots(self):
        n = self.n
        consumed = set()
        mux_inputs = defaultdict(list)
        for name, (kind, pins) in n.cells.items():
            if kind == "LUT4":
                init = n.init(name)
                for i in range(4):
                    if any(((init >> j) ^ (init >> (j ^ (1 << i)))) & 1 for j in range(16)):
                        consumed.add(n.canon(pins[f"I{i}"]))
            elif kind == "MUX2":
                mux_inputs[n.canon(pins["O"])].extend(n.canon(pins[p]) for p in ("I0", "I1", "S0"))
            else:
                for p, v in pins.items():
                    if p not in OUTPUT_PINS:
                        consumed.add(n.canon(v))
        pending = [x for x in consumed if x in mux_inputs]
        while pending:
            for x in mux_inputs.pop(pending.pop(), ()):
                if x not in consumed:
                    consumed.add(x)
                    if x in mux_inputs:
                        pending.append(x)
        # Every alias on the way from a live consumer back to its driver is in use.
        roots = set()
        for name, (kind, pins) in n.cells.items():
            if kind == "MUX2":
                if n.canon(pins["O"]) not in consumed:
                    continue
                inputs = [pins[p] for p in ("I0", "I1", "S0")]
            elif kind.startswith("DFF"):
                if n.canon(pins.get("CLK", "VCC")) == "VCC" and pins["Q"] not in consumed:
                    continue
                inputs = [v for p, v in pins.items() if p not in OUTPUT_PINS]
            elif kind == "LUT4":
                init = n.init(name)
                inputs = [pins[f"I{i}"] for i in range(4)
                          if any(((init >> j) ^ (init >> (j ^ (1 << i)))) & 1 for j in range(16))]
            else:
                inputs = [v for p, v in pins.items() if p not in OUTPUT_PINS]
            for v in inputs:
                roots.update(n.chain(v))
        roots |= consumed
        self.consumed = consumed
        self.roots = roots

    def mux_bits(self, row, col, dest):
        """Union of fuse bits of a tile mux (0-based tile)."""
        srcs = self.db[row, col].pips[dest]
        return set().union(*srcs.values())

    def mux_set(self, row, col, dest):
        tb = self.tiles[(row, col)]
        return any(tb[r][c] for r, c in self.mux_bits(row, col, dest))

    # ---------------------------------------------------------------- slices
    def _slices(self):
        n, db = self.n, self.db
        used = defaultdict(set)
        ram = set()
        for name, (kind, pins) in n.cells.items():
            p = rc(name)
            if not p:
                continue
            if kind == "RAM16SDP4":
                ram.add(p)
            elif kind in ("LUT4", "ALU") or kind.startswith("LUT"):
                m = re.search(r"_(?:LUT4|LUT\d|ALU)_(\d+)", name)
                used[p].add(("L", int(m[1])))
            elif kind.startswith("DFF"):
                clk = n.canon(pins.get("CLK", "VCC"))
                if clk != "VCC" or pins["Q"] in self.consumed:
                    used[p].add(("Q", int(name.rsplit("_", 1)[1])))
        # Clock classes.
        gt_src = {}
        for name, (kind, pins) in n.cells.items():
            if "CLK" in pins:
                ch = n.chain(pins["CLK"])
                for x in ch:
                    m = re.fullmatch(r"R(\d+)C(\d+)_GT(\d)0", x)
                    if m:
                        gt_src[(int(m[2]) - 1, int(m[1]) - 1 >= 28, int(m[3]))] = ch[-1]
        self.node_of = {}
        for k, (_, members) in db.nodes.items():
            for r, c, w in members:
                self.node_of[(r, c, w)] = k
        lb_tiles = set()
        for name, (kind, pins) in n.cells.items():
            if kind.startswith("DFF") and "CLK" in pins:
                src = n.canon(pins["CLK"])
                if re.fullmatch(r"R\d+C\d+_LB01", src):
                    lb_tiles.add(rc(src))
        self.free = []
        for r in range(1, db.rows + 1):
            for c in range(1, db.cols + 1):
                if "DFF0" not in db[r - 1, c - 1].bels or (r, c) in ram:
                    continue
                for k in range(3):
                    idx = (2 * k, 2 * k + 1)
                    if any((t, i) in used[(r, c)] for t in "LQ" for i in idx):
                        continue
                    if any(f"R{r}C{c}_{w}{i}" in self.roots for w in "FQ" for i in idx):
                        continue
                    if any(self.mux_set(r - 1, c - 1, f"{p}{i}") for p in ("A", "B", "C", "D", "SEL")
                           for i in idx):
                        continue
                    if any(self.mux_set(r - 1, c - 1, f"{p}{k}") for p in ("CE", "LSR", "CLK")):
                        continue
                    clock = None
                    nd = self.node_of.get((r - 1, c - 1, "GB30"))
                    m = re.fullmatch(r"X(\d+)Y(\d+)/GBO(\d)", nd or "")
                    if m and gt_src.get((int(m[1]), r - 1 >= 28, int(m[3]))) == L5_CLOCK:
                        clock = "L5"
                    elif (r, c) in lb_tiles:
                        clock = "REF"
                    self.free.append((r, c, k, clock))
        self.used_luts = used
        self._default_sources()

    def _default_sources(self):
        """LUT positions whose output is the zero-fuse source of a used input.

        A routing mux with no fuses set selects a default wire, often a LUT
        output of the same tile. A free LUT outputs constant 1 (the unpacker
        shows such inputs as VCC), so logic placed in it would drive them.
        """
        pin_nets = set()
        for name, (kind, pins) in self.n.cells.items():
            for p, v in pins.items():
                if p not in OUTPUT_PINS:
                    pin_nets.update(self.n.chain(v))
        self.forbidden_lut = set()
        for r, c, k, _ in self.free:
            tile, tb = self.db[r - 1, c - 1], self.tiles[(r - 1, c - 1)]
            for dest, srcs in tile.pips.items():
                if any(tb[a][b] for a, b in set().union(*srcs.values())):
                    continue
                for src, bits in srcs.items():
                    m = re.fullmatch(r"([FQ])(\d)", src)
                    if bits or not m or int(m[2]) // 2 != k:
                        continue
                    node = wire2global(r, c, self.db, dest)
                    if node in self.roots or node in pin_nets or f"R{r}C{c}_{dest}" in pin_nets:
                        if m[1] == "Q":
                            raise ValueError(f"R{r}C{c} {dest} uses free flip-flop output {src}")
                        self.forbidden_lut.add((r, c, int(m[2])))

    # --------------------------------------------------------------- routing
    tile_ok = None  # optional filter (0-based row, col) -> bool for new fuses

    def restrict(self, tile_ok):
        """Use only tiles accepted by ``tile_ok`` for new slices and routing."""
        self.tile_ok = tile_ok
        self.free = [s for s in self.free if tile_ok(s[0] - 1, s[1] - 1)]
        self.build_graph()

    def build_graph(self):
        r0, r1, c0, c1 = self.region
        db = self.db
        self.edges = defaultdict(list)  # src node -> [(dest node, (row, col, dest, src))]
        self.dest_of = {}
        self.occupied = set()
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                tile = db[row - 1, col - 1]
                tb = self.tiles[(row - 1, col - 1)]
                for dest, srcs in tile.pips.items():
                    if not ROUTABLE.fullmatch(dest):
                        continue
                    dnode = wire2global(row, col, db, dest)
                    bits = set().union(*srcs.values())
                    if any(tb[a][b] for a, b in bits) or dnode in self.roots:
                        self.occupied.add(dnode)
                    self.dest_of.setdefault(dnode, []).append((row, col, dest))
                    # Occupancy is taken from every tile; edges only where fuses may change.
                    if self.tile_ok and not self.tile_ok(row - 1, col - 1):
                        continue
                    for src in srcs:
                        if src in ("VCC", "VSS") or src.startswith("GB") or src.startswith("LB"):
                            continue
                        snode = wire2global(row, col, db, src)
                        if snode != dnode:
                            classes = tuple(self.bit_class(row - 1, col - 1, *b) for b in srcs[src])
                            self.edges[snode].append((dnode, (row, col, dest, src), classes))

    class_weight = [1.0] * 16

    def bit_class(self, row, col, lr, lc):
        """Word bit (0-15) that a fuse occupies in the native frame data."""
        _, scol, _, _ = imagepatch.bit_offset(row, col, lr, lc)
        return scol % 16

    def route(self, sources, target, blocked, allow_target=False):
        """A* from any node in ``sources`` to ``target`` through free nodes."""
        tr, tc = rc(target)
        def h(node):
            p = rc(node)
            return (abs(p[0] - tr) + abs(p[1] - tc)) / 8 if p else 0
        prev = {s: None for s in sources}
        heap = [(h(s), 0, s) for s in sources]
        heapq.heapify(heap)
        cost = {s: 0 for s in sources}
        while heap:
            _, g, node = heapq.heappop(heap)
            if node == target:
                path = []
                while prev[node] is not None:
                    node, pip = prev[node]
                    path.append(pip)
                return path[::-1]
            if g > cost.get(node, 1e9):
                continue
            for dnode, pip, classes in self.edges.get(node, ()):
                if dnode != target and (dnode in self.occupied or dnode in blocked):
                    continue
                if dnode == target and dnode in self.occupied and not allow_target:
                    continue
                if dnode == target and dnode in blocked:
                    continue
                ng = g + 1 + sum(self.class_weight[k] for k in classes)
                if ng < cost.get(dnode, 1e9):
                    cost[dnode] = ng
                    prev[dnode] = (node, pip)
                    heapq.heappush(heap, (ng + h(dnode), ng, dnode))
        return None

    def sources_of(self, net):
        """Nodes already carrying a stock net (the driver and its aliases)."""
        out, todo = {net}, [net]
        while todo:
            x = todo.pop()
            for y in self.n.fanout.get(x, ()):
                if y not in out:
                    out.add(y)
                    todo.append(y)
        return out
