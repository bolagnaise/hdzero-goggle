"""Simulated-flash checks for install_receiver.py (no USB)."""
import importlib.util, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('inst', HERE / 'install_receiver.py')
inst = importlib.util.module_from_spec(spec); sys.argv = ['x']; spec.loader.exec_module(inst)
PAGE = inst.PAGE_SIZE


class FakeSpi:
    def __init__(self, controller, fpga_id='ef4018'):
        self.mem = {'5680': bytearray(controller)}; self.sel = None; self.fpga_id = fpga_id; self.wel = False
    def select(self, n): self.sel = n
    def jedec_id(self): return bytes.fromhex('ef4014' if self.sel == '5680' else self.fpga_id)
    def read(self, a, n): return bytes(self.mem[self.sel][a:a + n])
    def transfer(self, c, n):
        if c in (b'\x05', b'\x35'): return b'\x00'
        if c == b'\x06': self.wel = True; return b''
        assert self.sel == '5680' and self.wel
        if c[0] == 0xD8:
            a = int.from_bytes(c[1:4], 'big'); self.mem['5680'][a:a + 65536] = b'\xff' * 65536
        elif c[0] == 0x02:
            a = int.from_bytes(c[1:4], 'big'); d = c[4:]
            self.mem['5680'][a:a + len(d)] = bytes(x & y for x, y in zip(self.mem['5680'][a:a + len(d)], d))
        self.wel = False; return b''


inst.wait_ready = lambda *a, **k: None
import recover_shared_select; recover_shared_select.wait_ready = lambda *a, **k: None
backup, candidate = inst.images()
s = FakeSpi(backup)
r = inst.write(s, candidate, 'backup', backup, candidate, 'test'); assert bytes(s.mem['5680']) == candidate and r['controller_state_after'] == 'candidate'
try: inst.write(s, candidate, 'backup', backup, candidate, 'test'); raise SystemExit('reinstall not refused')
except ValueError: pass
r = inst.write(s, backup, 'candidate', backup, candidate, 'test'); assert bytes(s.mem['5680']) == backup
other = bytearray(backup); other[5] ^= 1
try: inst.write(FakeSpi(bytes(other)), candidate, 'backup', backup, candidate, 'test'); raise SystemExit('other not refused')
except ValueError: pass
try: inst.state(FakeSpi(backup, 'ef401c'), backup, candidate); raise SystemExit('shared select not refused')
except ValueError: pass
for f in HERE.glob('backup-test-*.bin'): f.unlink()
print('5 simulated cases passed: install, refuse reinstall, undo, refuse unknown flash, refuse unconfigured FPGA')
