"""Build the recorder native HDMI output test (run 5) from the installed pulse-observer recorder image.

Changes relative to the observer (sampler/8339.img):
- 0x20070408: stock PIP1 callback prologue restored (frame sampler disabled), which
  frees the sampler's code at 0x2007E37C-0x2007E4F0.
- 0x2007E348: new hold wrapper (same call site 0x2007E128, same stage-7 trigger).
- 0x2007E0FC: the playback mode request now calls `pre` (frame.S), which selects
  the SDK HDMI output device before continuing to the stock request.
- 0x2007E37C: `pre` and read-only playback snapshots (frame.S).
"""
from hashlib import sha256
import importlib.resources, json, os, shutil, struct, subprocess, tempfile
from pathlib import Path
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
RECOVERY = HERE.parent.parent
BASE = 0x1FFFB000
OBSERVER_HASH = 'aeb54b7c7dbcd8f6161a51387aa6a571414e3ba370ae8a6ae752762939d9f05c'
STOCK_HASH = 'ccae315a799a3f9ebc46ef0516585361a9b3daea7c0b6331eaba151220db80b9'


def build():
    observer = (RECOVERY / 'pulse-observer-2026-12-02/sampler/8339.img').read_bytes()
    stock = (RECOVERY / 'v1.2.0/8339.img').read_bytes()
    if sha256(observer).hexdigest() != OBSERVER_HASH or sha256(stock).hexdigest() != STOCK_HASH:
        raise ValueError('Unexpected baseline image')
    app = bytearray(observer)
    changes = []

    def patch(address, data, expected=None):
        o = address - BASE
        if expected is not None and observer[o:o + len(expected)] != expected:
            raise ValueError(f'Unexpected bytes at {address:#x}')
        app[o:o + len(data)] = data
        changes.append([hex(address), len(data)])

    # Restore the stock PIP1 prologue: the observer's branch into the sampler is removed.
    patch(0x20070408, stock[0x20070408 - BASE:0x2007040C - BASE], bytes.fromhex('c13700ea'))
    if bytes(app[0x20070408 - BASE:0x2007040C - BASE]) != bytes.fromhex('70402de9'):
        raise ValueError('PIP1 prologue restore failed')
    # The hold call site must still branch to 0x2007E348.
    if observer[0x2007E128 - BASE:0x2007E12C - BASE] != struct.pack('<I', 0xFA000000 | ((0x2007E348 - 0x2007E128 - 8) >> 2)):
        raise ValueError('Hold call site differs')

    zig = shutil.which('zig') or str(importlib.resources.files('ziglang') / 'zig')
    env = dict(os.environ)
    with tempfile.TemporaryDirectory() as tmp:
        env.setdefault('ZIG_GLOBAL_CACHE_DIR', tmp + '/zg'); env.setdefault('ZIG_LOCAL_CACHE_DIR', tmp + '/zl')
        obj, elf = Path(tmp) / 'u.o', Path(tmp) / 'u.elf'
        subprocess.run(['clang', '-target', 'armv7-none-eabi', '-mthumb', '-march=armv7-a',
                        '-c', HERE / 'frame.S', '-o', obj], check=True)
        subprocess.run([zig, 'cc', '-target', 'arm-freestanding-eabi', '-mcpu=cortex_a7', '-nostdlib',
                        '-Wl,--build-id=none', '-Wl,-e,hold', f'-Wl,-T,{HERE / "frame.ld"}', obj, '-o', elf],
                       check=True, env=env)
        with elf.open('rb') as f:
            e = ELFFile(f)
            for name, address, room in (('.hold', 0x2007E348, 52), ('.diag', 0x2007E37C, 0x174)):
                s = e.get_section_by_name(name)
                if s['sh_addr'] != address or not 0 < s.data_size <= room:
                    raise ValueError(f'Bad section {name}')
                patch(address, s.data())
            pre = next(x['st_value'] for x in e.get_section_by_name('.symtab').iter_symbols() if x.name == 'pre')
    # ARM BL to the stock request helper becomes BLX to the Thumb stub.
    site, req = 0x2007E0FC, 0x2007E2F4
    if observer[site - BASE:site + 4 - BASE] != struct.pack('<I', 0xEB000000 | ((req - site - 8) >> 2)):
        raise ValueError('Playback request call site differs')
    if observer[site - 4 - BASE:site - BASE] != bytes.fromhex('4000a0e3'):
        raise ValueError('Expected mov r0, #0x40 before the request')
    target = pre & ~1
    off = target - site - 8
    patch(site, struct.pack('<I', 0xFA000000 | ((off >> 1) & 1) << 24 | ((off >> 2) & 0xFFFFFF)))
    digest = sha256(app).hexdigest()
    (HERE / '8339.img').write_bytes(app)
    report = dict(stock_sha256=STOCK_HASH, observer_sha256=OBSERVER_HASH, image_sha256=digest,
                  changes_relative_to_observer=changes, log='SD:\\PB.BIN 8-byte stage/value records',
                  trigger='stage 7 value 1 (playback request succeeded)', hold='64 x delay(500)',
                  hdmi='before the playback request (mode idle): AHC_SetDisplayOutputDev(2, 0) at 0x2001E6C8; result stage 0xD0F0, output byte 0xD0F1',
                  snapshots={'0': '64 steps left', '1': '44', '2': '24', '3': 'end or exit'},
                  record_stage='0xD000 + 16*snapshot + field',
                  fields=['iterations left', 'word 0x203390E4 (top byte = output byte 0x203390E7)', 'display configuration mode 0x20430AA4',
                          'PIP1 buffer Y address', 'MVOP state word 0x20490C14', 'GOP GWIN0 control 0x1F246A00',
                          'scaler input mux 0x1F243180', 'MVOP Y base low', 'MVOP Y base high', 'MVOP black-background byte'])
    (HERE / 'build-report.json').write_text(json.dumps(report, indent=2) + '\n')
    return digest


if __name__ == '__main__':
    print(build())
