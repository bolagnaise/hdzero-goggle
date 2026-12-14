"""Run the emitted test together with the native panel setup under Unicorn.

The panel is first initialised with a cold 0x200877B0 call (as at boot, with the
same stubs as route/trace_output.py). The hold then runs with the logger and
delay intercepted, while GETCFG and the native setup run for real. Checks that
the native code writes 40 and then 30 to 0x1F2C444C at the expected steps.
"""
import json, struct
from hashlib import sha256
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
BASE = 0x1FFFB000
LOGGER, DELAY, HOLD, PANEL = 0x2007E288, 0x2022C378, 0x2007E348, 0x200877B0
MODE, REC, VB = 0x20429EFD, 0x20434DAD, 0x1F2C444C
STUBS = {0x20219098, 0x2021af64, 0x2001d5c8, 0x2008e9d0, 0x20092268, 0x20092288, 0x20092334,
         0x201db780, 0x201db84c}
END = 0x207FF000


def run(exit_after=None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1F000000, 0x400000)
    uc.mem_map(0x1FFF0000, 0x900000)
    uc.mem_write(BASE, (HERE / '8339.img').read_bytes())
    log, delays, vb, panel = [], [], [], []
    state = {'hold': False}

    def code(u, addr, size, _):
        if addr in STUBS:
            u.reg_write(UC_ARM_REG_R0, 0); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif state['hold'] and addr == LOGGER:
            log.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif state['hold'] and addr == DELAY:
            delays.append(len(log))
            if exit_after is not None and len(delays) == exit_after:
                u.mem_write(MODE, b'\x62')
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif state['hold'] and addr == PANEL:
            panel.append(len(delays))
        elif addr == END:
            u.emu_stop()

    def mem(u, access, addr, size, val, _):
        if state['hold'] and addr == VB:
            vb.append((val, len(delays)))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, mem, begin=0x1F000000, end=0x1F3FFFFF)
    uc.mem_write(END, b'\xfe\xff\xff\xea')
    uc.reg_write(UC_ARM_REG_SP, 0x207FE000); uc.reg_write(UC_ARM_REG_LR, END)
    uc.emu_start(PANEL, END, count=200000)  # cold boot panel setup
    assert int.from_bytes(uc.mem_read(VB, 2), 'little') == 30, 'boot vertical blanking'
    uc.mem_write(MODE, b'\x40'); uc.mem_write(REC, b'\x00')
    uc.mem_write(END, b'\xfe\xe7')
    state['hold'] = True
    uc.reg_write(UC_ARM_REG_SP, 0x207FE000)
    uc.reg_write(UC_ARM_REG_R0, 7); uc.reg_write(UC_ARM_REG_R1, 1); uc.reg_write(UC_ARM_REG_LR, END | 1)
    uc.emu_start(HOLD | 1, END, count=2_000_000)
    assert uc.reg_read(UC_ARM_REG_SP) == 0x207FE000
    return log, delays, vb, panel, int.from_bytes(uc.mem_read(VB, 2), 'little')


def main():
    cases = {}
    log, delays, vb, panel, final = run()
    rec = dict(log[1:])
    assert len(delays) == 64 and panel == [20, 50], panel
    assert vb == [(40, 20), (30, 50)], vb
    assert rec[0xD026] == 40 and rec[0xD028] == 40 and rec[0xD038] == 30 and rec[0xD016] == 30 and final == 30
    cases['playback_full_window'] = dict(native_setup_calls_after_delays=panel, vblank_writes=vb, final=final)
    log, delays, vb, panel, final = run(exit_after=30)
    assert panel == [20, 30] and vb == [(40, 20), (30, 30)] and final == 30
    cases['exit_inside_window'] = dict(native_setup_calls_after_delays=panel, final=final)
    log, delays, vb, panel, final = run(exit_after=5)
    assert not panel and not vb and final == 30
    cases['exit_before_window'] = 'no native setup call, no write'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='Native panel setup runs with print and serial-command stubs; hardware timing is not modelled.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
