"""Offline HDZ3581 output replay, FPGA clock trace and saved USB timing checks."""
import argparse
import cmath
import csv
from hashlib import sha256
from importlib.resources import files
import json
from math import pi
from pathlib import Path
import re
import struct

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def replay(image, fail_commands=False):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                                   UC_ARM_REG_R6, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP)

    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0x1fff0000, 0x900000)
    u.mem_write(0x1fffb000, image)
    u.mem_map(0x1f000000, 0x400000)
    writes, names, events, commands = [], [], [], []
    stubs = {0x20219098, 0x2021af64, 0x2001d5c8, 0x2008e9d0,
             0x20092268, 0x20092288, 0x20092334}
    send = {0x201db780, 0x201db84c}
    config = 0x2041955c
    descriptor = 0x20419c58
    serial = 0x20419cec
    end, stack = 0x207ff000, 0x207fe000

    def read(addr, size=4):
        return int.from_bytes(u.mem_read(addr, size), "little")

    def hook(cpu, pc, size, _):
        if pc in (0x2008713c, 0x200871a4):
            text = bytes(cpu.mem_read(cpu.reg_read(UC_ARM_REG_R1), 48)).split(b"\0")[0]
            if text == b"Parallel RGB interface":
                check(pc == 0x2008713c and cpu.reg_read(UC_ARM_REG_R6) == config
                      and read(config + 4, 1) == 3, "RGB descriptor association")
            names.append(text.decode("ascii"))
        if pc in (0x20242218, 0x201dba00, 0x201e2bac, 0x201e2650, 0x201e25d0, 0x201e27d0):
            args = [cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            count = 3 if pc in (0x201e2650, 0x201e25d0) else int(pc != 0x20242218)
            events.append([hex(pc), args[:count]])
        if pc in send:
            commands.append(cpu.reg_read(UC_ARM_REG_R1))
        if pc in stubs or pc in send:
            cpu.reg_write(UC_ARM_REG_R0, int(pc in send and fail_commands))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def write(cpu, access, addr, size, value, _):
        writes.append([hex(cpu.reg_read(UC_ARM_REG_PC)), hex(addr), size, value])

    def run():
        u.reg_write(UC_ARM_REG_SP, stack)
        u.reg_write(UC_ARM_REG_LR, end)
        u.emu_start(0x200877b0, end, count=80000)
        check(u.reg_read(UC_ARM_REG_PC) == end and u.reg_read(UC_ARM_REG_SP) == stack,
              "Panel setup did not return cleanly")

    u.hook_add(UC_HOOK_CODE, hook)
    u.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x1f000000, end=0x1f3fffff)
    check(read(0x2006cc9c) == 0xeb000000 | ((0x200877b0-0x2006cca4)//4), "Boot call")
    check(read(descriptor + 0x6c) == 0x20242218 and read(descriptor + 0x8c, 1) == 0,
          "Descriptor mismatch")
    check(read(descriptor + 0x7c) == 0x20242150 and read(0x20242158) == config,
          "Panel configuration getter")
    run()
    check(names == ["CCIR601 Interface", "Parallel RGB interface", "HX8394"], "Panel order")
    check(read(0x20434e70) == descriptor and read(descriptor + 0x8c, 1) == 1, "Panel selection")
    check(events == [["0x20242218", []], ["0x201dba00", [serial]], ["0x201e2bac", [74250000]],
                     ["0x201e2650", [260, 40, 370]], ["0x201e25d0", [25, 5, 30]],
                     ["0x201e27d0", [20]]], "Output call sequence")
    check(len(commands) == 19 and read(config + 4, 1) == 3, "Unexpected startup")
    expected = {0x1f2c4490: 1280, 0x1f2c4494: 720, 0x1f2c4450: 260, 0x1f2c4454: 370,
                0x1f2c4458: 0x528, 0x1f2c4448: 25, 0x1f2c444c: 30, 0x1f2c4460: 0x30,
                0x1f203c50: 0x10, 0x1f203d28: 0, 0x1f203d2c: 255,
                0x1f206720: 0x8ba0, 0x1f206724: 0x2e}
    for a, value in expected.items():
        check(read(a, 2) == value and any(x[1:] == [hex(a), 2, value] for x in writes),
              f"Output register {a:#x}")
    fields = list(struct.unpack("<9I4B", u.mem_read(serial + 0x14, 40)))
    check(fields == [720, 40, 220, 60, 1280, 5, 10, 30, 0, 60, 3, 3, 1], "Serial profile")
    check(read(0x20490084) == 661440 and read(0x1f34421c) == 0x30870
          and read(0x1f34422c) == 1280 and read(0x1f344214) == 1, "Serial setup")
    clock = read(config + 0x34)
    check(clock == 74250000, "Pixel clock request")
    line = read(0x1f2c4490, 2) + read(0x1f2c4454, 2)
    frame = read(0x1f2c4494, 2) + read(0x1f2c444c, 2)
    result = dict(enumerated=names[:2], selected=names[2], type=read(config + 4, 1),
                  setup_calls=events.copy(), serial_profile=fields, command_calls=len(commands),
                  pixel_clock_request_hz=clock, line_total=line, frame_total=frame,
                  nominal_line_hz=clock // line, nominal_frame_hz=clock // (line * frame),
                  writes=writes.copy())
    writes.clear()
    events.clear()
    commands.clear()
    run()
    check(not commands and events == result["setup_calls"][2:], "Warm setup guard")
    check(all(read(a, 2) == v for a, v in expected.items()), "Warm timing mismatch")
    result["repeat_writes"] = len(writes)
    return result


def physical_logs(panel, live):
    def records(path, digest):
        data = path.read_bytes()
        check(sha256(data).hexdigest() == digest, "Unexpected bench log")
        return [list(row) for row in struct.iter_unpack("<II", data)]

    playback = records(panel, "4e23c611c9082f09d392c771ff6c8ae4ea615a7074055c6b4c7d84ff91099cb0")
    snapshot = records(live, "4a68d710bec5c2a8255ecdba8265abd536d493be08e754226550252e42113056")
    check(playback[4:12] == [[71, 64], [131, 64], [136, 1], [145, 0], [146, 0],
                              [146, 1], [147, (1280 << 16) | 720], [148, 1]], "Panel log")
    check([snapshot[i] for i in (0, 5, 6, 8)] ==
          [[229, 98], [234, 0x20419c58], [235, 0x30001], [237, 98]], "Live snapshot")
    return dict(playback=playback[4:12], mode_62=[snapshot[i] for i in (0, 5, 6, 8)])


def trace_fpga(path, db):
    from verify_route_replies import DualBusModel, OUTPUT_ENABLE_BAR, load_model, netlist, SELECTOR

    load_model(path, shift_link=True, fold_tied_inputs=True)
    text = path.read_text()
    # Apicula can put a macro reference on either side of an assignment.
    macros = dict(re.findall(r"^\x60define (\w+) (\x60?\w+)$", text, re.M))

    def expand(n):
        while n.startswith(chr(96)):
            n = macros[n[1:]]
        return n

    aliases = {}
    for x, y in re.findall(r"^assign (\x60?\w+) = (\x60?\w+);", text, re.M):
        x, y = expand(x), expand(y)
        if x != y:
            aliases.setdefault(x, set()).add(y)
    for name, (_, ends) in db.nodes.items():
        if "/BSRAM" in name:
            physical = [f"R{r+1}C{c+1}_{w}" for r, c, w in ends if not w.startswith("BSRAM")]
            if len(physical) == 1:
                for r, c, w in ends:
                    if w.startswith("BSRAM"):
                        aliases.setdefault(f"R{r+1}C{c+1}_{w}", set()).add(physical[0])

    def chain(n):
        nodes = [expand(n)]
        while nodes[-1] in aliases:
            parent, = aliases[nodes[-1]]
            check(parent not in nodes, "Alias loop")
            nodes.append(parent)
        return nodes

    def src(n):
        return chain(n)[-1]

    locs = dict(re.findall(r'^IO_LOC "([^"]+)" ([^;]+);', path.with_suffix(".cst").read_text(), re.M))
    package = db.pinout["GW2A-18C"]["UBGA324"]
    for pad, cell in [("L5", "R55C27_IBUF_A"), ("C2", "R55C2_IBUF_A"), ("D3", "R55C6_IBUF_B")]:
        check(package[pad][0] == locs[cell], f"Constraint mismatch for {pad}")
    check(package["L5"] == ("IOB27A", ["GCLKT_5"]), "Unexpected clock pin")
    body, = re.findall(r"^BSRAM BSRAM_42 \(\n(.*?)^\);", text, re.M | re.S)
    ram = dict(re.findall(r"\.(\w+)\((\x60?\w+)\)", body))
    clock = src(ram["CLKA"])
    check(clock == "R31C28_F1" and src(ram["CEA"]) == "R52C46_Q1", "RAM input port")

    def flop(q):
        kind, _, ports = netlist.drivers[q]
        check(kind.startswith("DFF") and src(ports["CLK"]) == clock, f"Wrong clock at {q}")
        return src(ports["D"])

    def verify_lut(out, sources, fn):
        kind, cell, ports = netlist.drivers[out]
        check(kind == "LUT4", cell)
        inputs = [src(ports[f"I{i}"]) for i in range(4)]
        truth = netlist.tables[cell]
        for row in range(16):
            check((truth >> row & 1) == fn(*[(row >> inputs.index(n)) & 1 for n in sources]), cell)
        return hex(truth)

    def pad_wire(out, cell):
        check(netlist.drivers[out][:2] == ("IBUF", cell), f"Missing {cell}")
        return out

    polarity = "R14C45_Q0"
    clk = verify_lut(clock, [pad_wire("R55C27_F6", "R55C27_IBUF_A"), polarity], lambda x, p: x ^ p)
    data = {}
    for i in (*range(8), *range(9, 17)):
        data[f"DIA{i}"] = src(ram[f"DIA{i}"])
        flop(data[f"DIA{i}"])
    check(len(set(data.values())) == 16, "Repeated RAM data input")
    mux = lambda s, external, internal: internal if s else external
    c2 = verify_lut(flop("R52C46_Q1"), [SELECTOR, pad_wire("R55C2_F6", "R55C2_IBUF_A"),
                                        "R48C47_Q0"], mux)
    d3 = verify_lut(flop("R52C47_Q0"), [SELECTOR, pad_wire("R55C6_Q6", "R55C6_IBUF_B"),
                                        "R43C52_Q2"], mux)
    check(flop("R52C40_Q3") == "R52C40_F3", "Control delay")
    verify_lut("R52C40_F3", ["R52C47_Q0"], lambda x: x)
    netlist.outputs = [netlist.visit(n) for n in (*netlist.SELECTED_NETS, OUTPUT_ENABLE_BAR)]
    netlist.visit(polarity)
    model = DualBusModel((0, 0))
    tests = []
    for addr, reg, val, want in ((0x64, 0x8c, 1, 1), (0x64, 0x8d, 2, 1), (0x65, 0x8c, 0, 1),
                                 (0x64, 0x8c, 2, 0), (0x64, 0x8c, 255, 1), (0x64, 0x8c, 0, 0)):
        model.select(0)
        model.packet(addr, reg, val, 8)
        got = model.state[model.order.index(polarity)]
        check(got == want, "Clock polarity replay")
        tests.append([addr, reg, val, got])
    return dict(clock_path=chain(ram["CLKA"]), clock_input=package["L5"], clock_lut=clk,
                inversion=polarity, write_tests=tests, data_flops=data, c2_lut=c2, d3_lut=d3)


def phase(times, hz):
    return round(abs(sum(cmath.exp(2j*pi*hz*t) for t in times)) / len(times), 6) if times else None


def summarize(c2, d3):
    def window(rows):
        check(all(v in (0, 128) for t, v in rows), "Unexpected USB reply")
        check(all(a[0] < b[0] for a, b in zip(rows, rows[1:])), "Nonmonotonic timestamps")
        return [(t, v) for t, v in rows if 4 <= t < 45]

    c2, d3 = window(c2), window(d3)
    highs = [t for t, v in d3 if v]
    intervals = [b-a for a, b in zip(highs, highs[1:]) if b-a < 1]
    result = dict(d3_reads=len(d3), d3_high=len(highs), c2_reads=len(c2),
                  c2_high=sum(bool(v) for _, v in c2), gaps_under_1s=len(intervals))
    for hz in (60, 90):
        matches = sum(abs(dt*hz-round(dt*hz))/hz <= .0003 for dt in intervals)
        result[str(hz)] = dict(high_phase=phase(highs, hz), all_phase=phase([t for t, _ in d3], hz),
                               short_gap_matches=matches)
    return result


def captures():
    results = {}
    for stem in ("route-20261214/sd-in-boot", "route-20261214/sd-out", "timing-20261214/playback"):
        report = json.loads((EVIDENCE / (stem + ".json")).read_text())
        lanes = report["lanes"]
        check(report["valid_capture"] and len(lanes) == 18 and "L5" not in lanes, stem)
        results[stem] = summarize(lanes["C2"]["samples"], lanes["D3"]["samples"])
    for stem in ("timing-clip", "no-clip", "rf-transmitter-off", "rf-visible"):
        pins = {"C2": [], "D3": []}
        with (EVIDENCE / (stem + ".csv")).open() as f:
            for row in csv.DictReader(f):
                if row["pin"] in pins:
                    pins[row["pin"]].append((float(row["elapsed_seconds"]), int(row["reply_hex"], 16)))
        results[stem] = summarize(pins["C2"], pins["D3"])
    return results


def main():
    from apycula import chipdb
    from trace_recorder_uart import IMAGES

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stock_arm", "observer_arm", "stock_fpga", "diagnostic_fpga", "panel_log", "live_log"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = dict(usb=captures(), historical_logs=physical_logs(args.panel_log, args.live_log))
    for name, path in (("stock", args.stock_arm), ("observer", args.observer_arm)):
        image = path.read_bytes()
        check(sha256(image).hexdigest() == IMAGES[name], "Unexpected recorder image")
        cold = replay(image)
        check(cold == replay(image, fail_commands=True), "Command status changed output setup")
        check(cold == result.setdefault("recorder", cold), "Observer setup differs from stock")
    result["arm_sha256"] = IMAGES
    db = chipdb.load_chipdb(files("apycula") / "GW2A-18C.msgpack.xz")
    models = json.loads((EVIDENCE / "bit1-trace.json").read_text())["models"]
    result["fpga"] = {}
    for key, path in (("stock", args.stock_fpga), ("diagnostic", args.diagnostic_fpga)):
        check(sha256(path.read_bytes()).hexdigest() == models[key]["verilog_sha256"],
              "Use the pinned unpack for this trace")
        result["fpga"][key] = trace_fpga(path, db)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
