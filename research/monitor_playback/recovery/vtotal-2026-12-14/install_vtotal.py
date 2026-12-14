"""Install or undo the recorder vertical-total test (recorder flash only).

--check    read-only: flash IDs, and recorder sectors 0x000000, 0x070000 and
           0x080000 must hold either the pulse observer or this diagnostic.
--install  saves those three sectors to backup-<time>.bin, then writes the
           diagnostic's sectors with page read-back. Needs --confirm.
--undo     writes the pulse observer's sectors back with read-back.
The controller and FPGA flash are never written.
"""
import argparse, hashlib, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from restore_flash_windows import BLOCK_SIZE, PAGE_SIZE, write_changed_blocks  # noqa: E402
from build_monitor_display_test import usb_lock  # noqa: E402

PACKAGE = json.loads((HERE / 'package.json').read_text())
SECTORS = tuple(int(s, 16) for s in PACKAGE['changed_sectors'])
CANDIDATE = HERE / 'candidate-8339-raw.bin'
H = lambda b: hashlib.sha256(b).hexdigest()


def images():
    cand = CANDIDATE.read_bytes()
    if H(cand) != PACKAGE['candidate_raw_sha256']:
        raise ValueError('candidate raw image differs from package.json')
    obs = bytearray(cand)
    # The observer image differs only in the listed sectors; rebuild it from
    # the saved observer raw if present, else from the published hashes.
    src = HERE / 'observer-8339-raw.bin'
    if src.exists():
        obs = src.read_bytes()
    else:
        raise FileNotFoundError('observer raw image needed for undo/check')
    if H(obs) != PACKAGE['observer_raw_sha256']:
        raise ValueError('observer raw image differs from package.json')
    for s in SECTORS:
        sec = PACKAGE['changed_sectors'][f'{s:#x}']
        if H(obs[s:s + BLOCK_SIZE]) != sec['observer'] or H(cand[s:s + BLOCK_SIZE]) != sec['candidate']:
            raise ValueError(f'sector {s:#x} hash differs')
    return bytes(obs), cand


def read_sector(spi, s):
    return b''.join(spi.read(a, PAGE_SIZE) for a in range(s, s + BLOCK_SIZE, PAGE_SIZE))


def state(spi, obs, cand):
    spi.select('8339')
    out = {}
    for s in SECTORS:
        data = read_sector(spi, s)
        out[f'{s:#08x}'] = ('observer' if data == obs[s:s + BLOCK_SIZE] else
                            'diagnostic' if data == cand[s:s + BLOCK_SIZE] else 'other:' + H(data)[:12])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--check', action='store_true'); g.add_argument('--install', action='store_true')
    g.add_argument('--undo', action='store_true')
    ap.add_argument('--confirm', default='')
    a = ap.parse_args()
    obs, cand = images()
    if a.install and a.confirm.lower() != PACKAGE['candidate_raw_sha256'][:12]:
        ap.error('--install needs --confirm with the first 12 hex digits of the candidate SHA-256')
    from backup_flash_macos_direct import LibusbPort, ReadOnlySpi
    from restore_flash_macos_direct import WritableSpi
    op = 'check' if a.check else 'install' if a.install else 'undo'
    receipt = {'operation': op, 'candidate_raw_sha256': PACKAGE['candidate_raw_sha256'],
               'observer_raw_sha256': PACKAGE['observer_raw_sha256'],
               'controller_write_attempted': False, 'fpga_write_attempted': False}
    with usb_lock():
        spi = (ReadOnlySpi if a.check else WritableSpi)(LibusbPort())
        spi.max_scan_chunk = PAGE_SIZE
        spi.open()
        try:
            for name, jedec in (('5680', 'ef4014'), ('fpga', 'ef4018'), ('8339', 'ef4018')):
                spi.select(name)
                if spi.jedec_id().hex() != jedec:
                    raise ValueError(f'Unexpected {name} flash ID')
            before = state(spi, obs, cand)
            receipt['recorder_sectors_before'] = before
            if any(v.startswith('other') for v in before.values()):
                raise ValueError(f'Recorder sector holds neither image; no write made: {before}')
            if not a.check:
                spi.select('8339')
                backup = b''.join(read_sector(spi, s) for s in SECTORS)
                name = HERE / f'backup-{op}-{time.strftime("%Y%m%dT%H%M%S")}.bin'
                name.write_bytes(backup)
                receipt['backup'] = {'file': name.name, 'sha256': H(backup), 'sectors': [f'{s:#08x}' for s in SECTORS]}
                goal = cand if a.install else obs
                write_changed_blocks(spi, '8339', goal, '', SECTORS, verify_full=False)
                after = state(spi, obs, cand)
                receipt['recorder_sectors_after'] = after
                want = 'diagnostic' if a.install else 'observer'
                if any(v != want for v in after.values()):
                    raise OSError(f'read-back state differs: {after}')
        finally:
            spi.close()
    (HERE / f'usb-{op}.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=1))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyError) as e:
        sys.exit(str(e))
