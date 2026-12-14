"""Emulate the run-4 layer census hold under Unicorn.

The hold runs from 0x2007E348 with the logger, delay, MDrv_MVOP_SetBaseAdd and
MDrv_MVOP_SetBlackBG intercepted. PIP1's buffer Y address is seeded with the
values logged on hardware; the GOP halfwords with 0x0003 and 0x4001.
"""
import json, struct
from hashlib import sha256
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
BASE = 0x1FFFB000
LOGGER, DELAY, HOLD, SETBASE, BLACKBG = 0x2007E288, 0x2022C378, 0x2007E348, 0x201EB7BC, 0x201EB56C
MODE, REC, BUF = 0x20429EFD, 0x20434DAD, 0x2064C528
SCLGOP, GWIN = 0x1F2C2800, 0x1F246A00
END = 0x207FF000
FRAMES = [0x240AD000, 0x247B9000, 0x24433000, 0x245F6000, 0x24270000]


def run(exit_after=None, bad_frame=False):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1F000000, 0x400000)
    uc.mem_map(0x1FFF0000, 0x900000)
    uc.mem_write(BASE, (HERE / '8339.img').read_bytes())
    uc.mem_write(SCLGOP, struct.pack('<H', 0x0003)); uc.mem_write(GWIN, struct.pack('<H', 0x4001))
    uc.mem_write(MODE, b'\x40'); uc.mem_write(REC, b'\x00')
    log, delays, calls, gop = [], [], [], []

    def code(u, addr, size, _):
        if addr == LOGGER:
            log.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
        elif addr == DELAY:
            delays.append(len(log))
            u.mem_write(BUF + 0x28, struct.pack('<I', 0x24433123 if bad_frame else FRAMES[len(delays) % 5]))
            if exit_after is not None and len(delays) == exit_after:
                u.mem_write(MODE, b'\x62')
        elif addr == SETBASE:
            calls.append((len(delays), 'base', *(u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))))
        elif addr == BLACKBG:
            calls.append((len(delays), 'black', u.reg_read(UC_ARM_REG_R0)))
        else:
            return
        u.reg_write(UC_ARM_REG_R0, 1)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def mem(u, access, addr, size, val, _):
        if addr in (SCLGOP, GWIN):
            gop.append((len(delays), hex(addr), val & ((1 << (8 * size)) - 1)))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, mem, begin=0x1F000000, end=0x1F3FFFFF)
    uc.mem_write(BUF + 0x28, struct.pack('<I', 0x24433123 if bad_frame else FRAMES[0]))
    uc.mem_write(END, b'\xfe\xe7')
    uc.reg_write(UC_ARM_REG_SP, 0x207FE000)
    uc.reg_write(UC_ARM_REG_R0, 7); uc.reg_write(UC_ARM_REG_R1, 1); uc.reg_write(UC_ARM_REG_LR, END | 1)
    uc.emu_start(HOLD | 1, END, count=2_000_000)
    assert uc.reg_read(UC_ARM_REG_SP) == 0x207FE000, 'stack'
    final = struct.unpack('<HH', bytes(uc.mem_read(SCLGOP, 2)) + bytes(uc.mem_read(GWIN, 2)))
    return log, delays, calls, gop, final


def main():
    cases = {}
    log, delays, calls, gop, final = run()
    bases = [c for c in calls if c[1] == 'base']
    assert len(delays) == 64 and len(bases) == 30 and [c[0] for c in bases] == list(range(20, 50))
    assert all(c[2] == c[3] and c[2] in FRAMES and c[4:] == (1, 1) for c in bases)
    assert [c for c in calls if c[1] == 'black'] == [(20, 'black', 0)] and calls[1] == (20, 'black', 0)
    expect = [(26, '0x1f2c2800', 2), (32, '0x1f2c2800', 3), (32, '0x1f246a00', 0x4001),
              (38, '0x1f246a00', 0x4000), (44, '0x1f2c2800', 3), (44, '0x1f246a00', 0x4001),
              (64, '0x1f2c2800', 3), (64, '0x1f246a00', 0x4001)]
    assert gop == expect, gop
    assert final == (3, 0x4001)
    stages = [s for s, _ in log[1:]]
    assert stages == [0xD000 + 16 * k + i for k in (1, 5, 6, 5, 6, 4) for i in range(10)], [hex(x) for x in stages]
    rec = dict((s, v) for s, v in log[1:] if s & 0xF0 == 0x50)
    cases['playback_full_window'] = dict(frame_switches=30, unmute_after_delays=20,
                                         gop_writes=[list(x) for x in gop], final_gop=[hex(x) for x in final])
    log, delays, calls, gop, final = run(exit_after=30)
    assert gop == [(26, '0x1f2c2800', 2), (30, '0x1f2c2800', 3), (30, '0x1f246a00', 0x4001)] and final == (3, 0x4001), gop
    log, delays, calls, gop, final = run(exit_after=40)
    assert gop[-3:] == [(38, '0x1f246a00', 0x4000), (40, '0x1f2c2800', 3), (40, '0x1f246a00', 0x4001)] and final == (3, 0x4001), gop
    cases['exit_inside_window'] = 'exit during phase A or phase B writes both GOP halfwords back'
    log, delays, calls, gop, final = run(exit_after=5)
    assert not calls and not gop
    cases['exit_before_window'] = 'no MVOP call, no GOP write'
    log, delays, calls, gop, final = run(bad_frame=True)
    assert [c for c in calls if c[1] == 'base'] == [] and final == (3, 0x4001)
    cases['unaligned_frame_address'] = 'no SetBaseAdd; census and restore still run'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='MVOP, GOP, PIP1 and the scheduler are not modelled; SetBaseAdd and SetBlackBG are intercepted.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
