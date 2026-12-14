"""Compute GW2A-18C fuses for added slices, LUTs and routes with Apicula's packer."""
from apycula import gowin_pack as gp


class _Args:
    def get_device(self):
        return "GW2A-18C"

    def get_compress(self):
        return False


class FuseGen:
    def __init__(self):
        gp.wnames.select_wires("GW2A-18C")
        self.dev = gp.GW2A_18C(_Args(), None)
        self.cdb = self.dev.chipdb
        self.fuses = []

    def _bel(self, x, y, idx, typ, params=None, attrs=None):
        cell = gp.CellDesc(f"X{x}Y{y}/{typ}{idx}", typ, params or {}, attrs or {}, {})
        return gp.BelDesc(x, y, str(idx), cell)

    def lut(self, x, y, idx, init):
        bel = self._bel(x, y, idx, "LUT4", {"INIT": format(init, "016b")})
        self.fuses += self.dev.get_LUT4_fuses(bel)

    def dff(self, x, y, idx, typ="DFFE", sel_input=False):
        """Register a flip-flop; slice fuses are emitted by finish().

        With ``sel_input`` the flip-flop takes D from its SEL pin (REGx_SD)
        instead of from the LUT at the same position.
        """
        bel = self._bel(x, y, idx, typ)
        if not sel_input:
            self.fuses += getattr(self.dev, f"get_{typ}_fuses")(bel)
            return
        if typ != "DFFE":
            raise ValueError("SEL input is only used with DFFE")
        attrs = [gp.AttrVal("CEMUX_1", "UNKNOWN"), gp.AttrVal("CEMUX_CE", "SIG"),
                 gp.AttrVal(f"REG{idx % 2}_REGSET", "RESET"), gp.AttrVal("CLKMUX_CLK", "SIG"),
                 gp.AttrVal(f"REG{idx % 2}_SD", "0")]
        self.fuses += self.dev.get_common_ff_fuses(bel, attrs)

    def pip(self, x, y, src, dest):
        self.fuses += self.dev.get_all_pips_fuses([gp.PipDesc(x, y, src, dest)])

    def finish(self):
        self.fuses += self.dev.get_final_slice_fuses()
        out = {}
        for f in self.fuses:
            out.setdefault((f.x, f.y), set()).update(f.bits)
        return out
