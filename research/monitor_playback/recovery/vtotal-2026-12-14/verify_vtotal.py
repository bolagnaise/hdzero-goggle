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
    uc.mem_write(BG, b'\x02'); uc.mem_write(0x1F2C444C, b'\x1e\x00')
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
    VB = 0x1F2C444C
    cases = {}
    log, delays, writes = run(7, 1)
    vb = [(w[2], w[3]) for w in writes]
    assert all(w[0] == VB and w[1] == 2 for w in writes) and vb == [(40, 20), (30, 50)], writes
    assert log[0] == (7, 1) and len(delays) == 64
    rec = dict(log[1:])
    assert sorted({s >> 4 & 0xF for s, _ in log[1:]}) == [0, 1, 2, 3, 4]
    assert len(log) == 51 and rec[0xD010] == 44 and rec[0xD030] == 14 and rec[0xD040] == 0
    assert rec[0xD028] == 40 and rec[0xD038] == 30 and rec[0xD048] == 30
    cases['playback_full_window'] = dict(records=len(log), writes=vb)
    for st, v in ((7, 0), (6, 1), (71, 64)):
        log, delays, writes = run(st, v)
        assert log == [(st, v)] and not delays and not writes
    cases['non_trigger_records'] = 'logged once, no hold, no MMIO write'
    log, delays, writes = run(7, 1, exit_after=10)
    assert len(delays) == 10 and not writes
    cases['mode_exit_before_change'] = 'no write'
    log, delays, writes = run(7, 1, exit_after=30)
    assert [(w[2], w[3]) for w in writes] == [(40, 20), (30, 30)], writes
    assert dict(log[1:])[0xD048] == 30
    cases['mode_exit_inside_window'] = 'set 40, restored 30 on exit'
    log, delays, writes = run(7, 1, recording_after=55)
    assert [(w[2], w[3]) for w in writes] == [(40, 20), (30, 50)]
    cases['recording_after_restore'] = 'set and restored once'
    log, delays, writes = run(7, 1, mode=0x62)
    assert not delays and not writes and len(log) == 11
    cases['not_in_playback'] = 'snapshot 4 only, no write'
    log, delays, writes = run(7, 1, exit_after=1, pip_out=0)
    assert dict(log[1:])[0xD007] == 0
    cases['pip1_output_null'] = 'logged 0, no dereference'
    out = dict(image_sha256=sha256((HERE / '8339.img').read_bytes()).hexdigest(), cases=cases,
               limits='Logger, delay and MMIO are modelled; the timing generator is not.')
    (HERE / 'arm-verification.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
