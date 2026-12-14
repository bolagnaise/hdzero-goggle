"""Emulate run 5 (native HDMI output device before playback) under Unicorn.

Execution starts in the observer's playback starter at 0x2007E0E8 (the mode-0
request), with the media dispatcher 0x20022D60, AHC_SetDisplayOutputDev
0x2001E6C8, the logger and delay intercepted. It checks that the output switch
is called with (2, 0) between the mode-0 and mode-0x40 requests, that the
starter's registers and stage numbering are unchanged, and that the hold only
reads.
"""
import json, struct
from hashlib import sha256
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
BASE = 0x1FFFB000
LOGGER, DELAY, DISPATCH, OUTDEV = 0x2007E288, 0x2022C378, 0x20022D60, 0x2001E6C8
START, AFTER = 0x2007E0E8, 0x2007E12C
MODE, REC, OUTBYTE = 0x20429EFD, 0x20434DAD, 0x203390E7
END = 0x207FF000


def run(outdev_ret=1, accept=True, exit_after=None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1F000000, 0x400000)
    uc.mem_map(0x1FFF0000, 0x900000)
    uc.mem_write(BASE, (HERE / '8339.img').read_bytes())
    uc.mem_write(MODE, b'\x62'); uc.mem_write(REC, b'\x00'); uc.mem_write(OUTBYTE, b'\x01')
    events, delays, mmio = [], [], []

    def code(u, addr, size, _):
        r = lambda x: u.reg_read(x)
        if addr == LOGGER:
            events.append(('log', r(UC_ARM_REG_R0), r(UC_ARM_REG_R1)))
            ret = 0
        elif addr == DISPATCH:
            m = r(UC_ARM_REG_R0)
            events.append(('request', m, hex(r(UC_ARM_REG_R4)), r(UC_ARM_REG_R5)))
            u.mem_write(MODE, bytes([m]))
            ret = 1 if (m != 0x40 or accept) else 0
        elif addr == OUTDEV:
            events.append(('outdev', r(UC_ARM_REG_R0), r(UC_ARM_REG_R1), u.mem_read(MODE, 1)[0]))
            if outdev_ret: u.mem_write(OUTBYTE, b'\x05')
            ret = outdev_ret
        elif addr == DELAY:
            delays.append(1)
            if exit_after and len(delays) == exit_after: u.mem_write(MODE, b'\x62')
            ret = 0
        else:
            return
        u.reg_write(UC_ARM_REG_R0, ret)
        lr = r(UC_ARM_REG_LR)
        u.reg_write(UC_ARM_REG_PC, lr)

    def mem(u, access, addr, size, val, _):
        mmio.append(hex(addr))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, mem, begin=0x1F000000, end=0x1F3FFFFF)
    sp = 0x207FE000
    uc.mem_write(END, b'\x00\x00\xa0\xe1')
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_R4, 1); uc.reg_write(UC_ARM_REG_R5, 5)
    # Emulate only from the mode-0 request to just after the hold call.
    uc.emu_start(START, AFTER, count=3_000_000)
    assert uc.reg_read(UC_ARM_REG_SP) == sp, 'stack'
    assert uc.reg_read(UC_ARM_REG_R4) == 1, 'r4'
    return events, len(delays), mmio, uc.mem_read(OUTBYTE, 1)[0]


def main():
    cases = {}
    ev, nd, mmio, ob = run()
    seq = [e for e in ev if e[0] != 'log' or e[1] in (0x46, 0x47, 7, 0xD0F0, 0xD0F1)]
    assert seq[:7] == [('log', 0x46, 0), ('request', 0, '0x1', 6), ('outdev', 2, 0, 0), ('log', 0xD0F0, 1),
                       ('log', 0xD0F1, 5), ('log', 0x47, 0x40), ('request', 0x40, '0x1', 7)], seq[:7]
    assert seq[7] == ('log', 7, 1)
    snaps = [e[1] for e in ev if e[0] == 'log' and e[1] >= 0xD000 and e[1] < 0xD0F0]
    assert snaps == [0xD000 + 16 * k + i for k in range(4) for i in range(10)], [hex(x) for x in snaps]
    assert dict((e[1], e[2]) for e in ev if e[0] == 'log')[0xD001] >> 24 == 5
    assert nd == 64 and mmio == []
    cases['accepted_playback'] = 'mode 0 request, then AHC_SetDisplayOutputDev(2, 0) with mode idle, logs 0xD0F0=1 and 0xD0F1=5, then the stock 0x40 request (stage 0x47) and record (7, 1); 4 read-only snapshots; no MMIO writes'
    ev, nd, mmio, ob = run(outdev_ret=0)
    seq = [e for e in ev if e[0] != 'log' or e[1] in (0x46, 0x47, 7, 0xD0F0, 0xD0F1)]
    assert seq[2:7] == [('outdev', 2, 0, 0), ('log', 0xD0F0, 0), ('log', 0xD0F1, 1), ('log', 0x47, 0x40), ('request', 0x40, '0x1', 7)]
    cases['output_switch_refused'] = 'result 0 and output byte 1 are logged; playback request still issued'
    ev, nd, mmio, ob = run(accept=False)
    reqs = [e[1] for e in ev if e[0] == 'request']
    assert reqs == [0, 0x40, 0, 0x62] and not any(e[0] == 'log' and 0xD000 <= e[1] < 0xD0F0 for e in ev) and nd == 0
    cases['playback_refused'] = 'stock fallback to live mode 0x62; no hold'
    ev, nd, mmio, ob = run(exit_after=30)
    snaps = [e[1] for e in ev if e[0] == 'log' and 0xD000 <= e[1] < 0xD0F0]
    assert snaps == [0xD000 + 16 * k + i for k in (0, 1, 3) for i in range(10)] and nd == 30
    cases['exit_during_hold'] = 'end snapshot logged at exit'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='The SDK output switch, its HDMI initialiser, the media dispatcher and the display hardware are stubbed; this checks the patch control flow, register preservation and logging only.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
