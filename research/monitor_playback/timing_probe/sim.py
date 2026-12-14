"""Two-clock cycle simulation of the diagnostic logic.

``cells`` maps an output net to (inputs, init, clock, ce). Clocked cells hold
state; combinational cells are evaluated from the current state and the
external nets. External nets are the stock capture registers and the I2C
pointer, supplied by a stimulus.
"""
import heapq


class Logic:
    def __init__(self, cells):
        self.cells = cells
        self.comb = [n for n, c in cells.items() if c[2] is None]
        self.state = {n: 0 for n, c in cells.items() if c[2]}
        self.ext = {}
        order, seen = [], set()

        def visit(n, stack=()):
            if n in seen or n not in cells or cells[n][2]:
                return
            if n in stack:
                raise ValueError(f"combinational loop at {n}")
            for i in cells[n][0]:
                visit(i, stack + (n,))
            seen.add(n)
            order.append(n)
        for n in self.comb:
            visit(n)
        self.order = order

    def values(self):
        v = dict(self.ext)
        v.update(self.state)
        for n in self.order:
            ins, init, _, _ = self.cells[n]
            v[n] = (init >> sum(v[i] << k for k, i in enumerate(ins))) & 1
        return v

    def clock(self, domain, v=None):
        v = v or self.values()
        nxt = dict(self.state)
        for n, (ins, init, clk, ce) in self.cells.items():
            if clk != domain:
                continue
            if ce is not None and not v[ce]:
                continue
            nxt[n] = (init >> sum(v[i] << k for k, i in enumerate(ins))) & 1
        self.state = nxt


def run(logic, *, l5_period, ref_period, cycles, video, pointer=0x00, pointer_at=None,
        stock_names, start=0):
    """Simulate ``cycles`` L5 periods.

    ``video(n)`` returns (c2, d3, data_word) presented by the stock capture
    registers during L5 cycle n. ``pointer_at(t)`` may change the I2C pointer.
    ``stock_names`` maps roles to stock net names.
    """
    c2n, d3n, data, ptr = (stock_names[k] for k in ("c2", "d3", "data", "pointer"))
    events = [(0.0, 0, "L5"), (ref_period / 3, 1, "REF")]
    n = start
    for net in (c2n, d3n, *data):
        logic.ext.setdefault(net, 0)
    while n < start + cycles:
        t, order, dom = heapq.heappop(events)
        p = pointer_at(t) if pointer_at else pointer
        for bit, net in enumerate(ptr):
            logic.ext[net] = (p >> bit) & 1
        if dom == "L5":
            logic.clock("L5")
            c2, d3, word = video(n)
            logic.ext[c2n], logic.ext[d3n] = c2, d3
            for bit, net in enumerate(data):
                logic.ext[net] = (word >> bit) & 1
            n += 1
            heapq.heappush(events, (t + l5_period, 0, "L5"))
        else:
            logic.clock("REF")
            heapq.heappush(events, (t + ref_period, 1, "REF"))
    logic.position = n
    return logic
