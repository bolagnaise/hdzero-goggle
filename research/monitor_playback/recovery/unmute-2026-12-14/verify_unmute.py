"""Execute the emitted hold/diag code on the built recorder image (unicorn).

Logger and delay are intercepted. Checks: the stage-7/value-1 trigger, the
mode and recording guards, the five snapshots of ten records, the un-mute
write on the expected iterations, register preservation, and the return.
"""
import json, struct, sys
from hashlib import sha256
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
BASE = 0x1FFFB000
LOGGER, DELAY, HOLD = 0x2007E288, 0x2022C378, 0x2007E348
MODE, REC, BG = 0x20429EFD, 0x20434DAD, 0x1F2C1E48
RET = 0x20790000


def run(stage, value, mode=0x40, rec=0, exit_after=None, recording_after=None, pip_out=0x2034F000):
    img = (HERE / '8339.img').read_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1F000000, 0x400000)
    uc.mem_map(0x1FFF0000, 0x20800000 - 0x1FFF0000)
    uc.mem_write(BASE, img)
    uc.mem_write(MODE, bytes([mode])); uc.mem_write(REC, bytes([rec]))
    uc.mem_write(BG, b'\x02')
    uc.mem_write(0x1F2C1E84, struct.pack('<HHHHH', 0x1234, 0, 0x0056, 0, 0x789A))
    uc.mem_write(0x2034F578 + 0x20, struct.pack('<I', pip_out))
    if pip_out:
        uc.mem_write(pip_out + 0x98, struct.pack('<I', 0x2034E04C))
    uc.mem_write(RET, b'\xfe\xe7')  # thumb b .
    log, delays, writes = [], [], []

    def code(u, addr, size, _):
        if addr == LOGGER:
            log.append((u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)))
            for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12):
                u.reg_write(r, 0xDEAD0000)  # clobber caller-saved registers
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif addr == DELAY:
            if u.reg_read(UC_ARM_REG_R0) != 500: raise AssertionError('delay argument')
            delays.append(len(log))
            if exit_after is not None and len(delays) == exit_after: u.mem_write(MODE, b'\x62')
            if recording_after is not None and len(delays) == recording_after: u.mem_write(REC, b'\x01')
            for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12):
                u.reg_write(r, 0xDEAD0000)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif addr == RET:
            u.emu_stop()

    def mem(u, access, addr, size, val, _):
        if 0x1F000000 <= addr < 0x1F400000:
            writes.append((addr, size, val, len(delays)))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, mem)
    sp = 0x20780000
    uc.reg_write(UC_ARM_REG_SP, sp)
    for i, r in enumerate((UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8)):
        uc.reg_write(r, 0x11110000 + i)
    uc.reg_write(UC_ARM_REG_R0, stage); uc.reg_write(UC_ARM_REG_R1, value)
    uc.reg_write(UC_ARM_REG_LR, RET | 1)
    uc.emu_start(HOLD | 1, RET, count=2_000_000)
    kept = [uc.reg_read(r) for r in (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8)]
    if kept != [0x11110000 + i for i in range(5)] or uc.reg_read(UC_ARM_REG_SP) != sp:
        raise AssertionError('callee-saved registers or stack not preserved')
    return log, delays, writes


def main():
    cases = {}
    # Playback started: full window.
    log, delays, writes = run(7, 1)
    assert log[0] == (7, 1) and len(delays) == 64
    snaps = sorted({s >> 4 & 0xF for s, _ in log[1:]})
    assert snaps == [0, 1, 2, 3, 4], snaps
    assert all(len([1 for s, _ in log[1:] if s >> 4 & 0xF == k]) == 10 for k in snaps)
    assert all(s & 0xF000 == 0xD000 for s, _ in log[1:])
    bg = [w for w in writes if w[0] == BG]
    assert len(writes) == len(bg) == 44 and all(w[1] == 1 and w[2] == 0 for w in bg), writes[:3]
    assert bg[0][3] == 20, bg[0]  # first write after 20 delays
    rec = {s: v for s, v in log[1:]}
    assert rec[0xD001] == 2 and rec[0xD011] == 2 and rec[0xD021] == 0, 'BG byte before/after'
    assert rec[0xD000] == 64 and rec[0xD010] == 44 and rec[0xD030] == 24 and rec[0xD040] == 0
    assert rec[0xD004] == 0x1234 and rec[0xD005] == 0x0056 and rec[0xD006] == 0x789A
    assert rec[0xD007] == 0x2034E04C
    cases['playback_full_window'] = dict(records=len(log), delays=len(delays), bg_writes=len(bg),
                                         first_write_after_delays=bg[0][3])
    # Not the trigger: only the original record.
    for st, v in ((7, 0), (6, 1), (71, 64)):
        log, delays, writes = run(st, v)
        assert log == [(st, v)] and not delays and not writes
    cases['non_trigger_records'] = 'logged once, no hold, no MMIO write'
    # Mode leaves playback before the un-mute.
    log, delays, writes = run(7, 1, exit_after=10)
    assert len(delays) == 10 and not writes and {s >> 4 & 0xF for s, _ in log[1:]} == {0, 4}
    assert dict(log[1:])[0xD040] == 54
    cases['mode_exit_before_unmute'] = dict(delays=10, records=len(log))
    # Recording starts after the un-mute began.
    log, delays, writes = run(7, 1, recording_after=30)
    assert len(delays) == 30 and len(writes) == 10
    cases['recording_starts_mid_window'] = dict(delays=30, bg_writes=len(writes))
    # Not in playback at the trigger: final snapshot only.
    log, delays, writes = run(7, 1, mode=0x62)
    assert not delays and not writes and len(log) == 11
    cases['not_in_playback'] = 'snapshot 4 only, no write'
    # PIP1 output pointer null or outside RAM: no dereference.
    log, delays, writes = run(7, 1, exit_after=1, pip_out=0)
    assert dict(log[1:])[0xD007] == 0
    cases['pip1_output_null'] = 'logged 0, no dereference'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='Logger, delay and MMIO are modelled; native DISP/MVOP behaviour is not.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
