"""Turn a placed and routed plan into fuse changes, keep the frame-data
histogram neutral, and write the patched image."""
from collections import Counter, defaultdict

import design
import fabric
import imagepatch
from netparse import live_nets
from build import permute_init
from fusegen import FuseGen

SPLIT_FRAME = 1342  # earlier images were checked on frames < 1342 and on all frames


def feature_bits(db, row, col, kind, name):
    """All fuse bits of a LUT or routing mux (0-based tile)."""
    tile = db[row, col]
    if kind == "lut":
        return set().union(*tile.bels[name].flags.values())
    return set().union(*tile.pips[name].values())


class Fuses:
    def __init__(self, fab, d, plan):
        self.f, self.d, self.db = fab, d, fab.db
        self.plan = plan
        self.owned = defaultdict(set)    # tile -> bits whose value this patch decides
        self.gen = FuseGen()
        self.notes = []
        self.lut_bits = {}

    def lut(self, row, col, idx, init):
        """Truth-table fuses only: a fuse is set for each row whose output is 0.

        Apicula's LUT packer would also emit slice-mode fuses, which must not
        touch slices that hold stock flip-flops.
        """
        flags = self.db[row, col].bels[f"LUT{idx}"].flags
        bits = self.lut_bits.setdefault((row, col), set())
        for r in range(16):
            if not (init >> r) & 1:
                bits |= flags[r]

    def own(self, row, col, kind, name, stock_value_allowed=False):
        bits = feature_bits(self.db, row, col, kind, name)
        if not stock_value_allowed:
            tile = self.f.tiles[(row, col)]
            if any(tile[lr][lc] for lr, lc in bits):
                raise ValueError(f"R{row + 1}C{col + 1} {name} is already configured")
        self.owned[(row, col)] |= bits

    enable_branches = False  # switch on the GT->GBO row branch feeding each L5 GB30

    def branch_of(self, row, col):
        """(row, col, index) of the branch buffer driving GB30 of a 0-based tile."""
        if not hasattr(self.f, "_gbo"):
            self.f._gbo = {}
            for _, (_, members) in self.db.nodes.items():
                gbo = [m for m in members if m[2].startswith("GBO")]
                if len(gbo) == 1:
                    for m in members:
                        self.f._gbo[m] = gbo[0]
        r, c, w = self.f._gbo[(row, col, "GB30")]
        return r, c, int(w[3:])

    def build(self):
        d, plan, g = self.d, self.plan, self.gen
        self.branches = set()
        place = {k: tuple(v) for k, v in plan["place"].items()}
        self.expect_clear = defaultdict(set)
        for name, (r, c, i) in place.items():
            cell = d.cells[name]
            if not cell.bypass:
                init = permute_init(cell.init, plan["pins"][name])
                self.lut(r - 1, c - 1, i, init)
                self.own(r - 1, c - 1, "lut", f"LUT{i}")
            if cell.clock:
                g.dff(c - 1, r - 1, i, "DFFE", sel_input=cell.bypass)
                k = i // 2
                src = "GB30" if cell.clock == "L5" else "LB01"
                g.pip(c - 1, r - 1, src, f"CLK{k}")
                self.own(r - 1, c - 1, "pip", f"CLK{k}")
                if cell.clock == "L5" and self.enable_branches:
                    br, bc, idx = self.branch_of(r - 1, c - 1)
                    if (br, bc, idx) not in self.branches:
                        self.branches.add((br, bc, idx))
                        g.pip(bc, br, f"GT{idx}0", f"GBO{idx}")
                        self.own(br, bc, "pip", f"GBO{idx}")
        inject_pins = set()
        for b, (lut, pin, _) in design.INJECT.items():
            r, c = fabric.rc(lut)
            inject_pins.add((r, c, f"{'ABCD'[pin]}{int(lut.rsplit('_', 1)[1])}"))
        seen = {}
        for net, sink, path in plan["routes"]:
            for row, col, dest, src in path:
                if seen.setdefault((row, col, dest), src) != src:
                    raise ValueError(f"R{row}C{col} {dest} has two sources")
                g.pip(col - 1, row - 1, src, dest)
                self.own(row - 1, col - 1, "pip", dest, (row, col, dest) in inject_pins)
        # Reply injection: the formerly ignored input now carries inj<b>.
        for b, (lut, pin, forced) in design.INJECT.items():
            r, c = fabric.rc(lut)
            idx = int(lut.rsplit("_", 1)[1])
            old = self.f.n.init(lut)
            new = 0
            for row in range(16):
                bit = forced if (row >> pin) & 1 else (old >> row) & 1
                new |= bit << row
            self.lut(r - 1, c - 1, idx, new)
            self.own(r - 1, c - 1, "lut", f"LUT{idx}", True)
            self.notes.append({"lut": lut, "pin": "ABCD"[pin], "old_init": f"0x{old:04x}",
                               "new_init": f"0x{new:04x}"})
        wanted = g.finish()
        for (row, col), bits in self.lut_bits.items():
            wanted.setdefault((col, row), set()).update(bits)
        changes = defaultdict(dict)
        tiles = self.f.tiles
        for (x, y), bits in wanted.items():
            key = (y, x)
            for lr, lc in bits:
                if (lr, lc) not in self.owned[key] and not tiles[key][lr][lc]:
                    # slice mode fuse: must have been clear in a free slice
                    self.owned[key].add((lr, lc))
        for key, bits in self.owned.items():
            want = wanted.get((key[1], key[0]), set())
            for lr, lc in bits:
                value = int((lr, lc) in want)
                if tiles[key][lr][lc] != value:
                    changes[key][(lr, lc)] = value
        # Slice fuses already set by stock in tiles we share must be unchanged.
        for (x, y), bits in wanted.items():
            for lr, lc in bits:
                if not tiles[(y, x)][lr][lc] and (lr, lc) not in changes[(y, x)]:
                    raise ValueError(f"Unowned fuse at {(y, x, lr, lc)}")
        self.changes = changes
        return changes

    # --------------------------------------------------------------- balance
    def classify(self, row, col, lr, lc):
        frame, scol, _, _ = imagepatch.bit_offset(row, col, lr, lc)
        return (frame < SPLIT_FRAME, scol % 16)

    def imbalance(self, changes):
        tiles = self.f.tiles
        net = Counter()
        for key, bits in changes.items():
            for (lr, lc), value in bits.items():
                net[self.classify(*key, lr, lc)] += value - tiles[key][lr][lc]
        return net

    # Only LUTs whose output nothing uses, and none whose output is the
    # zero-fuse default source of a routing mux in its tile (images B, C, D and
    # the balancing-only image, which used VCC/VSS-tied "unreachable" rows, did
    # not configure; the tiny probe, unused outputs only, did).
    dead_only = False

    def default_fed(self):
        """(row, col, lut) whose F output an unfused mux in the tile selects by default."""
        out = set()
        for (r, c), tb in self.f.tiles.items():
            for dest, srcs in self.db[r, c].pips.items():
                if any(tb[a][b] for a, b in set().union(*srcs.values())):
                    continue
                for src, bits in srcs.items():
                    if not bits and len(src) == 2 and src[0] == "F" and src[1].isdigit():
                        out.add((r, c, int(src[1])))
        return out

    def spare_rows(self):
        """Fuse bits whose value cannot affect the stock design.

        These are truth-table rows of stock LUTs that can never be addressed
        (an input tied to VCC is 0, or one tied to VSS is 1), and every row of
        stock LUTs whose output nothing uses. Rows where two inputs on one net
        differ are not used: routing skew can select them briefly.
        """
        n, f, tiles = self.f.n, self.f, self.f.tiles
        live = live_nets(n)
        fed = self.default_fed() if self.dead_only else set()
        out = []
        for name, (kind, pins) in n.cells.items():
            if kind != "LUT4" or "_ALU" in name:
                continue
            m = fabric.rc(name)
            if not m:
                continue
            key = (m[0] - 1, m[1] - 1)
            if f.tile_ok and not f.tile_ok(*key):
                continue
            idx = int(name.rsplit("_", 1)[1])
            nets = [n.canon(pins[f"I{i}"]) for i in range(4)]
            out_net = n.canon(pins["F"])
            dead = out_net not in live
            fixed = [i for i in range(4) if nets[i] == "VCC"]
            low = [i for i in range(4) if nets[i] in ("VSS", "GND")]
            same = []
            if not (dead or fixed or low or same):
                continue
            if self.dead_only and (not dead or (key[0], key[1], idx) in fed):
                continue
            flags = self.db[key].bels[f"LUT{idx}"].flags
            owned = self.owned.get(key, set())
            for row in range(16):
                reachable = all((row >> i) & 1 for i in fixed) and \
                    not any((row >> i) & 1 for i in low) and \
                    all(((row >> i) ^ (row >> j)) & 1 == 0 for i, j in same)
                if reachable and not dead:
                    continue
                for lr, lc in flags[row]:
                    if (lr, lc) in owned:
                        continue
                    out.append((key, (lr, lc), tiles[key][lr][lc], name, row))
        return out

    def balance(self):
        net = self.imbalance(self.changes)
        pool = defaultdict(list)
        for key, bit, value, name, row in self.spare_rows():
            pool[(self.classify(*key, *bit), value)].append((key, bit, name, row))
        used = []
        for cls, delta in sorted(net.items()):
            # delta > 0: need clears of bits now 1; delta < 0: need sets of bits now 0
            want = 1 if delta > 0 else 0
            options = pool[(cls, want)]
            if len(options) < abs(delta):
                raise ValueError(f"Not enough spare rows for {cls}: need {abs(delta)}, have {len(options)}")
            for key, bit, name, row in options[:abs(delta)]:
                self.changes[key][bit] = 1 - want
                used.append([name, row, want, 1 - want])
        if any(self.imbalance(self.changes).values()):
            raise ValueError("Balancing failed")
        self.balance_rows = used
        return used
