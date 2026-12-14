"""Emulate the HDMI decoded-frame hold under Unicorn.

The hold runs from 0x2007E348 with the logger, delay and MDrv_MVOP_SetBaseAdd
intercepted. PIP1's buffer object and frame info are seeded as the pulse
observer recorded them on hardware; the MVOP Y/UV base registers hold the
playback value 0x35B800 logged today.
"""
import json, struct
from hashlib import sha256
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
BASE = 0x1FFFB000
LOGGER, DELAY, HOLD, SETBASE, BLACKBG = 0x2007E288, 0x2022C378, 0x2007E348, 0x201EB7BC, 0x201EB56C
MODE, REC, BUF, FI, MVOP = 0x20429EFD, 0x20434DAD, 0x2064C528, 0x2064C5F0, 0x1F2C1E84
END = 0x207FF000
FRAMES = [0x240AD000, 0x247B9000, 0x24433000, 0x245F6000, 0x24270000]


def run(exit_after=None, valid=True):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1F000000, 0x400000)
    uc.mem_map(0x1FFF0000, 0x900000)
    uc.mem_write(BASE, (HERE / '8339.img').read_bytes())
    for off, v in ((0, 0xB800), (4, 0x35), (8, 0x7A00), (12, 0x37)):
        uc.mem_write(MVOP + off, struct.pack('<H', v))
    uc.mem_write(FI + 0x18, struct.pack('<II', 1280 if valid else 0, 720))
    uc.mem_write(FI + 0x20, b'\x04')
    uc.mem_write(MODE, b'\x40'); uc.mem_write(REC, b'\x00')
    log, delays, calls = [], [], []

    def code(u, addr, size, _):
        if addr == LOGGER:
            log.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
        elif addr == DELAY:
            delays.append(len(log))
            u.mem_write(BUF + 0x28, struct.pack('<I', FRAMES[len(delays) % len(FRAMES)]))
            if exit_after is not None and len(delays) == exit_after:
                u.mem_write(MODE, b'\x62')
        elif addr == BLACKBG:
            calls.append((len(delays), 'black', u.reg_read(UC_ARM_REG_R0)))
        elif addr == SETBASE:
            calls.append((len(delays), *(u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))))
        else:
            return
        u.reg_write(UC_ARM_REG_R0, 1)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.mem_write(BUF + 0x28, struct.pack('<I', FRAMES[0]))
    uc.mem_write(END, b'\xfe\xe7')
    uc.reg_write(UC_ARM_REG_SP, 0x207FE000)
    uc.reg_write(UC_ARM_REG_R0, 7); uc.reg_write(UC_ARM_REG_R1, 1); uc.reg_write(UC_ARM_REG_LR, END | 1)
    uc.emu_start(HOLD | 1, END, count=2_000_000)
    assert uc.reg_read(UC_ARM_REG_SP) == 0x207FE000, 'stack'
    return log, delays, calls


def main():
    saved = (0x35B800 << 3) + 0x20000000, (0x377A00 << 3) + 0x20000000
    cases = {}
    log, delays, calls = run()
    shows = [c for c in calls if c[3:] == (1, 1)]
    assert len(delays) == 64 and len(shows) == 30, (len(delays), len(shows))
    assert [c[0] for c in shows] == list(range(20, 50))
    assert all(c[1] == c[2] and c[1] in FRAMES for c in shows)
    blacks = [c for c in calls if c[1] == 'black']
    assert blacks == [(20, 'black', 0), (50, 'black', 1)], blacks
    assert calls[-1] == (50, *saved, 1, 0) and len(calls) == 33
    assert calls.index((20, 'black', 0)) == 1, 'un-mute right after the first switch'
    stages = [s for s, _ in log[1:]]
    assert stages == [0xD000 + 16 * k + i for k in range(5) for i in range(10)], 'records'
    rec = dict(log[1:])
    assert rec[0xD013] == 1280 and rec[0xD014] == 720 and rec[0xD016] == 0xB800 and rec[0xD017] == 0x35
    cases['playback_full_window'] = dict(frame_switches=len(shows), first_after_delays=shows[0][0],
                                         last_after_delays=shows[-1][0], restore=[hex(x) for x in calls[-1][1:]])
    log, delays, calls = run(exit_after=30)
    assert len([c for c in calls if c[3:] == (1, 1)]) == 10 and calls[-1] == (30, *saved, 1, 0)
    assert [c for c in calls if c[1] == 'black'] == [(20, 'black', 0), (30, 'black', 1)]
    cases['exit_inside_window'] = dict(frame_switches=10, restore_after_delays=30)
    log, delays, calls = run(exit_after=5)
    assert not calls
    cases['exit_before_window'] = 'no MVOP call'
    log, delays, calls = run(valid=False)
    assert calls == [(20, 'black', 0), (50, 'black', 1), (50, *saved, 1, 0)], calls
    cases['invalid_frame_object'] = 'no frame switch; un-mute at 44, mute and saved base written back at 14'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='MVOP, PIP1 and the scheduler are not modelled; SetBaseAdd is intercepted.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
