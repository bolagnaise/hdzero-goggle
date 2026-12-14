#!/usr/bin/env python3
"""Build the one-byte receiver selector test (FPGA external inputs when no RF lock).

The receiver's source-state routine (physical backup 0x61D2) writes FPGA register
0x64:0x8D. With its saved flag set (no RF lock: playback, transmitter off) it writes
the immediate 0x02 (mov A,#02h at 0x6287, immediate byte 0x6288). This build changes that
immediate to 0x01: selector bit 0 set (external input pads), bit 1 override clear.
The flag-clear path (0x00 at 0x62A1, normal RF live view) and the 0x10 startup write
(0x5E0A) are unchanged.

The 1 MiB controller flash stores the 8051 code bit-permuted (HDZero post_script.py);
no checksum is applied by that script. Only controller sector 0 changes.
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from build_monitor_display_test import original_images  # noqa: E402
from decode_monitor_mcu import FORWARD, INVERSE  # noqa: E402

BACKUP_SHA = 'fb35263f0bc62cc1a43889da4313af3ace756c086aad8ef69d4bc6ed515b4055'
SITE, OLD, NEW = 0x6288, 0x02, 0x01
CONTEXT = bytes.fromhex('d007ef6026 900858 748d f0 e4 a3 f0 90085a 7402 f0'.replace(' ', ''))
CONTEXT_AT = 0x6276


def build():
    encoded = original_images()['5680']
    if hashlib.sha256(encoded).hexdigest() != BACKUP_SHA or len(encoded) != 1 << 20:
        raise ValueError('Unexpected controller backup')
    code = bytearray(encoded.translate(INVERSE))
    if bytes(code[CONTEXT_AT:CONTEXT_AT + len(CONTEXT)]) != CONTEXT or code[SITE] != OLD:
        raise ValueError('Selector write context differs')
    code[SITE] = NEW
    candidate = bytes(code).translate(FORWARD)
    diff = [i for i in range(len(encoded)) if encoded[i] != candidate[i]]
    if diff != [SITE]:
        raise ValueError(f'Unexpected changed offsets {diff}')
    if any(encoded[o:o + 65536] != candidate[o:o + 65536] for o in range(65536, 1 << 20, 65536)):
        raise ValueError('Change escaped sector 0')
    (HERE / 'candidate-5680.bin').write_bytes(candidate)
    report = dict(
        backup_sha256=BACKUP_SHA, candidate_sha256=hashlib.sha256(candidate).hexdigest(),
        changed_offset=hex(SITE), decoded_old=hex(OLD), decoded_new=hex(NEW),
        encoded_old=hex(encoded[SITE]), encoded_new=hex(candidate[SITE]),
        sector0_backup_sha256=hashlib.sha256(encoded[:65536]).hexdigest(),
        sector0_candidate_sha256=hashlib.sha256(candidate[:65536]).hexdigest(),
        effect='No-RF-lock state writes 0x64:0x8D = 0x01 instead of 0x02 (external pads selected, bit-1 override clear). RF-lock state (0x00) and startup (0x10) unchanged.')
    (HERE / 'build-report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    print(json.dumps(build(), indent=1))
