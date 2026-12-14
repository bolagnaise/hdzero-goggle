#!/usr/bin/env python3
"""Install or undo the one-byte receiver selector test on the controller (DM5680) flash.

Only controller sector 0x000000 is written. The full 1 MiB controller flash is read
and must equal either the October backup or this candidate; nothing else is accepted.
The FPGA and recorder flashes are not selected for writing.

Modes:
  (none)                      offline: print hashes
  --check                     read-only USB: report controller state
  --install --confirm <sha12> backup -> candidate (sector 0)
  --undo --confirm UNDO       candidate -> backup (sector 0)
After a write, remove battery and USB for 10 s before booting.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(1, str(ROOT / 'timing_probe')); sys.path.insert(0, str(HERE))
from build_monitor_display_test import original_images, usb_lock  # noqa: E402
from restore_flash_windows import BLOCK_SIZE, PAGE_SIZE  # noqa: E402
from recover_shared_select import erase_and_program, read_range, status, SR1_PROTECT, SR2_CMP  # noqa: E402
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location('receiver_build', HERE / 'build.py')
build = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(build)

SIZE = 1 << 20
H = lambda b: hashlib.sha256(b).hexdigest()


def images():
    backup = original_images()['5680']
    report = build.build()
    candidate = (HERE / 'candidate-5680.bin').read_bytes()
    if H(backup) != build.BACKUP_SHA or H(candidate) != report['candidate_sha256']:
        raise ValueError('Image hashes differ from the build')
    if backup[BLOCK_SIZE:] != candidate[BLOCK_SIZE:]:
        raise ValueError('Candidate differs outside sector 0')
    return backup, candidate


def state(spi, backup, candidate):
    spi.select('fpga')
    fpga_id = spi.jedec_id().hex()
    spi.select('5680')
    if spi.jedec_id().hex() != 'ef4014':
        raise ValueError('Controller selection does not show the controller flash ID ef4014')
    if fpga_id == 'ef401c':
        raise ValueError('FPGA selection shows the shared-select ID: FPGA not configured; do not write')
    sr1, sr2 = status(spi)
    if sr1 & SR1_PROTECT or sr2 & SR2_CMP:
        raise ValueError('Controller flash block protection is set')
    current = read_range(spi, 0, SIZE)
    name = 'backup' if current == backup else 'candidate' if current == candidate else 'other'
    return name, current, {'controller_state': name, 'controller_sha256': H(current),
                           'fpga_selection_id': fpga_id, 'status': [hex(sr1), hex(sr2)]}


def write(spi, image, expected_name, backup, candidate, label):
    name, current, report = state(spi, backup, candidate)
    if name != expected_name:
        raise ValueError(f'Controller is {name}, expected {expected_name}; nothing written')
    stamp = time.strftime('%Y%m%dT%H%M%S')
    (HERE / f'backup-{label}-{stamp}.bin').write_bytes(current)
    report['backup_file'] = f'backup-{label}-{stamp}.bin'
    erase_and_program(spi, '5680', image, 0)
    spi.select('5680')
    after = read_range(spi, 0, SIZE)
    if after != image:
        raise OSError('Controller flash does not equal the target after writing; rerun the same command')
    report['controller_state_after'] = 'candidate' if image == candidate else 'backup'
    report['controller_sha256_after'] = H(after)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    m = p.add_mutually_exclusive_group()
    m.add_argument('--check', action='store_true')
    m.add_argument('--install', action='store_true')
    m.add_argument('--undo', action='store_true')
    p.add_argument('--confirm', default='')
    a = p.parse_args()
    backup, candidate = images()
    if not (a.check or a.install or a.undo):
        print(json.dumps({'offline': 'passed', 'backup_sha256': H(backup), 'candidate_sha256': H(candidate)}, indent=1))
        return
    if a.install and a.confirm != H(candidate)[:12]:
        p.error(f'--install needs --confirm {H(candidate)[:12]}')
    if a.undo and a.confirm != 'UNDO':
        p.error('--undo needs --confirm UNDO')
    from backup_flash_macos_direct import LibusbPort
    from restore_flash_macos_direct import WritableSpi

    class Spi(WritableSpi):
        def transfer(self, command, response_length):
            if command == b'\x35' and response_length == 1:
                return self._exchange(command, response_length)
            if a.check and command not in (b'\x05',) and command[:1] not in (b'\x9f', b'\x03'):
                raise ValueError('check mode is read-only')
            return super().transfer(command, response_length)

    with usb_lock():
        spi = Spi(LibusbPort()); spi.max_scan_chunk = PAGE_SIZE; spi.open()
        try:
            if a.check:
                report = state(spi, backup, candidate)[2]
            elif a.install:
                report = write(spi, candidate, 'backup', backup, candidate, 'install')
            else:
                report = write(spi, backup, 'candidate', backup, candidate, 'undo')
        finally:
            spi.close()
    mode = 'check' if a.check else 'install' if a.install else 'undo'
    (HERE / f'usb-{mode}-{time.strftime("%Y%m%dT%H%M%S")}.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyError) as e:
        sys.exit(str(e))
