"""Logical netlist for the L5 timing and frame-signature diagnostic.

Every flip-flop is paired with the LUT at the same slice position, whose
output drives the flip-flop's D input. Nets named ``stock:<wire>`` are
existing signals in the installed FPGA image. All counters are Fibonacci
LFSRs that start from zero, so the Mac decodes them with a discrete log.
"""
import os
from dataclasses import dataclass, field

# Existing L5-domain capture registers (see ../route/README.md).
C2Q = "stock:R52C46_Q1"
D3Q = "stock:R52C47_Q0"
DATA = ("R54C46_Q0", "R54C46_Q1", "R52C46_Q5", "R53C47_Q0", "R53C47_Q1", "R53C47_Q2",
        "R53C47_Q3", "R52C47_Q3", "R53C46_Q3", "R53C46_Q2", "R53C46_Q0", "R53C46_Q1",
        "R53C47_Q5", "R53C46_Q5", "R53C47_Q4", "R53C46_Q4")  # RAM DIA0-7, DIA9-16
DATA = tuple("stock:" + q for q in DATA)
# I2C register pointer of the USB slave at 0x65, bits 0-7.
POINTER = tuple("stock:" + q for q in (
    "R11C48_Q4", "R12C48_Q2", "R11C48_Q2", "R11C46_Q0",
    "R11C50_Q2", "R13C50_Q4", "R14C50_Q2", "R11C50_Q3"))
# Reply bit injection: (stock LUT cell, unused input, forced output when active).
INJECT = {
    0: ("R12C42_LUT4_0", 1, 1),
    1: ("R16C53_LUT4_5", 0, 1),
    2: ("R16C43_LUT4_3", 1, 0),
    3: ("R13C49_LUT4_1", 1, 0),
    4: ("R11C39_LUT4_3", 1, 1),
    5: ("R16C43_LUT4_5", 0, 1),
    6: ("R16C52_LUT4_1", 2, 0),
    7: ("R12C51_LUT4_1", 1, 0),
}
BANK = 0xE0
STOCK_VERSION = 0x2C  # version reply of the installed 18-input image
# Variant A: every register. Variant B: frame period, signature and window and
# frame sequence only (the reduced first step); its other registers read zero.
# Variant C: B's logic, placed and routed only in logic tiles outside flash
# sector 0 (build.py --scope logic), after image B did not configure.
# Variant D: C's logic and scope, but the eight reply LUTs are left as they are
# (nothing drives the bank or version onto I2C; 0xFF still reads 0x2C).
# Variant E: C again, built with --balance unused (C's balancing broke configuration).
# Variant T: bisection control, one toggling flip-flop on L5 and its LUT, no
# reply injection (the version stays 0x2C); build with --scope logic.
VARIANT = os.environ.get("TIMING_PROBE_VARIANT", "A")
# Variant F: E with the L5 row branches switched on (build.py --clock-branches);
# version 0x3C because a version can only gain bits over 0x2C.
if VARIANT not in ("A", "B", "C", "D", "E", "F", "T"):
    raise ValueError("TIMING_PROBE_VARIANT must be A, B, C, D, E, F or T")
VERSION = {"A": 0x2D, "B": 0x2E, "C": 0x2F, "D": 0x2F, "E": 0x2F, "F": 0x3C,
           "T": STOCK_VERSION}[VARIANT]
INJECT_HINT = INJECT  # placement anchor for the inj cells
if VARIANT in ("D", "T"):
    INJECT = {}
REPLY_VERSION = VERSION if INJECT else STOCK_VERSION
if VERSION & STOCK_VERSION != STOCK_VERSION:
    raise ValueError("the version can only gain bits")

# Maximal-length tap sets, bit numbers 1..n (Xilinx XAPP052).
from lfsr import TAPS


def table(fn, n):
    """LUT INIT from a Python function of n inputs (I0 is the low row bit)."""
    init = 0
    for row in range(16):
        if fn(*[(row >> i) & 1 for i in range(n)]):
            init |= 1 << row
    return init


@dataclass
class Cell:
    name: str
    inputs: list
    init: int
    clock: str = None  # None: combinational LUT only; "L5" or "REF": LUT drives a flip-flop
    ce: str = None
    group: str = None  # placement hint

    @property
    def bypass(self):
        """A flip-flop that only copies one net takes it on SEL, leaving its LUT free."""
        return bool(self.clock) and len(self.inputs) == 1 and self.init == 0xAAAA

    @property
    def out(self):
        return self.name


@dataclass
class Design:
    cells: dict = field(default_factory=dict)
    registers: dict = field(default_factory=dict)  # name -> list of bit nets, LSB first
    taps: dict = field(default_factory=dict)
    inverted: set = field(default_factory=set)  # registers that hold complemented values

    def add(self, name, inputs, fn, clock=None, ce=None, group=None):
        if name in self.cells:
            raise ValueError(name)
        if len(inputs) > 4:
            raise ValueError(f"{name} has too many inputs")
        self.cells[name] = Cell(name, list(inputs), table(fn, len(inputs)), clock, ce, group)
        return name

    def lfsr(self, name, width, clock, clear=None, ce=None):
        """Counter s[i] <= s[i-1], s[0] <= XNOR(taps), cleared to zero by ``clear``.

        A counter with a clear stores the complement t = ~s, which needs fewer
        LUT fuses: t[i] <= t[i-1] | clear and t[0] <= XOR(taps of t) | clear.
        """
        bits = [f"{name}{i}" for i in range(width)]
        taps = [bits[t - 1] for t in TAPS[width]]
        if clear:
            fb = self.add(f"{name}_fb", taps, lambda *t: sum(t) & 1, group=name)
            for i, bit in enumerate(bits):
                src = fb if i == 0 else bits[i - 1]
                self.add(bit, [src, clear], lambda s, c: s | c, clock, ce, name)
            self.inverted.add(name)
        else:
            fb = self.add(f"{name}_fb", taps, lambda *t: 1 - (sum(t) & 1), group=name)
            for i, bit in enumerate(bits):
                src = fb if i == 0 else bits[i - 1]
                self.add(bit, [src], lambda s: s, clock, ce, name)
        self.registers[name] = bits
        self.taps[name] = TAPS[width]
        return bits

    def latch(self, name, sources, clock, ce, inverted=False):
        bits = [self.add(f"{name}{i}", [s], lambda x: x, clock, ce, name)
                for i, s in enumerate(sources)]
        self.registers[name] = bits
        if inverted:
            self.inverted.add(name)
        return bits


def build():
    d = Design()
    if VARIANT == "T":
        d.add("tiny", ["tiny"], lambda q: 1 - q, "L5", group="tiny")
        return d
    # Reference domain: 12-bit LFSR prescaler; the gate toggles once per 4,095 cycles.
    ref = d.lfsr("rp", 12, "REF")
    z = [d.add(f"rz{k}", ref[4 * k:4 * k + 4], lambda *b: int(not any(b)), "REF", group="rp")
         for k in range(3)]
    d.add("gate", ["gate", *z], lambda g, a, b, c: g ^ (a & b & c), "REF", group="rp")

    # L5 domain synchronisers and edge pulses.
    d.add("gs1", ["gate"], lambda x: x, "L5", group="ctl")
    d.add("gs2", ["gs1"], lambda x: x, "L5", group="ctl")
    d.add("gs3", ["gs2"], lambda x: x, "L5", group="ctl")
    d.add("we", ["gs2", "gs3"], lambda a, b: a ^ b, "L5", group="ctl")
    d.add("frz1", list(POINTER[4:]), lambda b4, b5, b6, b7: int(b7 and b6 and b5 and not b4),
          "L5", group="ctl")
    d.add("frz2", ["frz1"], lambda x: x, "L5", group="ctl")
    full = VARIANT == "A"
    if full:
        d.add("c2d", [C2Q], lambda x: x, "L5", group="ctl")
        d.add("c2r", [C2Q, "c2d"], lambda c, p: c & (1 - p), "L5", group="ctl")
        d.add("c2f", [C2Q, "c2d"], lambda c, p: (1 - c) & p, "L5", group="ctl")
    d.add("d3d", [D3Q], lambda x: x, "L5", group="ctl")
    d.add("d3r", [D3Q, "d3d"], lambda c, p: c & (1 - p), "L5", group="ctl")
    upd_w = d.add("upd_w", ["we", "frz2"], lambda w, f: w & (1 - f), group="ce")
    upd_f = d.add("upd_f", ["d3r", "frz2"], lambda r, f: r & (1 - f), group="ce")
    if full:
        upd_c = d.add("upd_c", ["c2f", "frz2"], lambda r, f: r & (1 - f), group="ce")
        c2n_ce = d.add("c2n_ce", ["c2r", "d3r"], lambda a, b: a | b, group="ce")
    sig_ce = d.add("sig_ce", [C2Q, "d3r"], lambda a, b: a | b, group="ce")

    # Counters and their readout latches.
    if full:
        d.latch("l5w_r", d.lfsr("l5w", 24, "L5", clear="we"), "L5", upd_w, True)
    d.latch("wseq_r", d.lfsr("wseq", 24, "L5", ce="we"), "L5", upd_w)
    d.latch("d3p_r", d.lfsr("d3p", 24, "L5", clear="d3r"), "L5", upd_f, True)
    if full:
        d.latch("c2l_r", d.lfsr("c2l", 16, "L5", clear="c2r"), "L5", upd_c, True)
        d.latch("c2n_r", d.lfsr("c2n", 12, "L5", clear="d3r", ce=c2n_ce), "L5", upd_f, True)
    d.lfsr("fseq", 8, "L5", ce=upd_f)

    # Frame signature: 16-bit MISR over captured words while C2 is high,
    # s <= ((s << 1) | fb) ^ word, cleared at D3. It is stored complemented
    # (u = ~s), which the 4 feedback taps leave unchanged: u[i] <= (u[i-1] ^ x) | clear.
    sig = [f"sig{i}" for i in range(16)]
    fb = d.add("sig_fb", [sig[15], sig[14], sig[12], sig[3]], lambda *t: 1 - (sum(t) & 1), group="sig")
    for i in range(16):
        prev = fb if i == 0 else sig[i - 1]
        d.add(sig[i], [prev, DATA[i], "d3r"], lambda p, x, r: (p ^ x) | r, "L5", sig_ce, "sig")
    d.registers["sig"] = sig
    d.inverted.add("sig")
    d.latch("sig_r", sig, "L5", upd_f, True)

    # Readout bytes 0xE0-0xEF; unused bits read zero.
    for name in ("l5w_r", "c2l_r", "c2n_r"):
        d.registers.setdefault(name, [None] * 24)
    regs = {
        0x0: d.registers["fseq"],
        0x1: d.registers["l5w_r"][0:8], 0x2: d.registers["l5w_r"][8:16], 0x3: d.registers["l5w_r"][16:24],
        0x4: d.registers["wseq_r"][0:8], 0x5: d.registers["wseq_r"][8:16], 0x6: d.registers["wseq_r"][16:24],
        0x7: d.registers["d3p_r"][0:8], 0x8: d.registers["d3p_r"][8:16], 0x9: d.registers["d3p_r"][16:24],
        0xA: d.registers["c2l_r"][0:8], 0xB: d.registers["c2l_r"][8:16],
        0xC: d.registers["c2n_r"][0:8], 0xD: d.registers["c2n_r"][8:12],
        0xE: d.registers["sig_r"][0:8], 0xF: d.registers["sig_r"][8:16],
    }
    regs = {k: [x for x in v if x] for k, v in regs.items()}
    d.readout = regs
    en = d.add("bank_en", list(POINTER[4:]), lambda b4, b5, b6, b7: int(b7 and b6 and b5 and not b4),
               group="mux")
    p = POINTER
    for b in range(8):
        col = [regs[k][b] if b < len(regs[k]) else None for k in range(16)]
        lvl = []
        for k in range(8):
            a, c = col[2 * k], col[2 * k + 1]
            ins = [x for x in (a, c) if x]
            if not ins:
                lvl.append(None)
                continue
            fa = (lambda s, x, y: y if s else x) if a and c else \
                ((lambda s, x: 0 if s else x) if a else (lambda s, y: y if s else 0))
            lvl.append(d.add(f"m{b}_0_{k}", [p[0], *ins], fa, group=f"mux{b}"))
        for level, sel in ((1, p[1]), (2, p[2])):
            nxt = []
            for k in range(0, len(lvl), 2):
                a, c = lvl[k], lvl[k + 1]
                if not a and not c:
                    nxt.append(None)
                    continue
                ins = [x for x in (a, c) if x]
                fa = (lambda s, x, y: y if s else x) if a and c else \
                    ((lambda s, x: 0 if s else x) if a else (lambda s, y: y if s else 0))
                nxt.append(d.add(f"m{b}_{level}_{k // 2}", [sel, *ins], fa, group=f"mux{b}"))
            lvl = nxt
        a, c = lvl
        ins = [x for x in (a, c) if x]
        fa = (lambda s, e, x, y: e & (y if s else x)) if a and c else \
            ((lambda s, e, x: e & (0 if s else x)) if a else (lambda s, e, y: e & (y if s else 0)))
        name = f"bank{b}" if (VERSION ^ STOCK_VERSION) >> b & 1 else f"inj{b}"
        d.add(name, [p[3], en, *ins], fa, group=f"mux{b}")
    # Register 0xFF reads 0x2C in the installed image; OR in the version bits.
    # (Added after the mux trees, and named without a suffix for bit 0, so that
    # variant A builds exactly as before.)
    for b in range(8):
        if (VERSION ^ STOCK_VERSION) >> b & 1:
            tag = b or ""
            vlo = d.add(f"ver_lo{tag}", list(p[:4]), lambda *x: int(all(x)), group=f"mux{b}")
            vhi = d.add(f"ver_hi{tag}", list(p[4:]), lambda *x: int(all(x)), group=f"mux{b}")
            d.add(f"inj{b}", [f"bank{b}", vlo, vhi], lambda a, x, y: a | (x & y), group=f"mux{b}")
    return d


if __name__ == "__main__":
    d = build()
    ffs = [c for c in d.cells.values() if c.clock]
    print(len(d.cells), "LUTs;", sum(c.clock == "L5" for c in ffs), "L5 FFs;",
          sum(c.clock == "REF" for c in ffs), "REF FFs")
