"""Unpack a native HDZ3581 FPGA image with Apicula into Verilog and constraints."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_panel_marker as native  # noqa: E402
from apycula import gowin_unpack  # noqa: E402


def unpack(image, base):
    base = Path(base)
    fs = base.with_suffix(".fs")
    fs.write_text(native.raw_to_fs(Path(image).read_bytes()))
    gowin_unpack._packages[native.DEVICE] = native.PACKAGE
    sys.argv = ["gowin_unpack", str(fs), "-d", native.DEVICE, "-o", str(base.with_suffix(".v")),
                "-s", str(base.with_suffix(".cst"))]
    gowin_unpack.main()
    return base.with_suffix(".v")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    print(unpack(sys.argv[1], sys.argv[2]))
