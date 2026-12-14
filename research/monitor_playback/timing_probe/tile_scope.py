"""Which tiles, tile types and flash sectors an FPGA image changes.

The 18-input image (installed, boots) changed only a known set of tile types
relative to stock. Image B also changed PLL, clock-divider, bel-less DSP-edge,
right-edge IO and main BSRAM/DSP tiles, plus sector 0, and did not configure.
This module derives the allowed tile types from stock -> 18-input and checks a
candidate against them.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

import imagepatch

HERE = Path(__file__).resolve().parent
MULTILANE = (HERE.parent / "recovery/selector-register-2026-12-09/usb-video-readback"
             / "multilane/fpga-multilane.img")
SECTOR = 0x10000


def stock_image(length):
    sys.path.insert(0, str(HERE.parent))
    from build_monitor_display_test import original_images
    return original_images()["fpga"][:length]


def tile_changes(a_tiles, b_tiles):
    """{(row, col): changed fuse count}, 0-based tiles."""
    out = {}
    for key, ta in a_tiles.items():
        tb = b_tiles[key]
        n = int((np.asarray(ta) != np.asarray(tb)).sum())
        if n:
            out[key] = n
    return out


def sectors(a, b):
    return sorted({i // SECTOR for i in range(len(a)) if a[i] != b[i]})


def tile_bels(db, key):
    return sorted(db[key].bels)


def allowed_types(stock_tiles, source_tiles):
    db = imagepatch.chipdb()
    return {int(db.grid[r][c]) for r, c in tile_changes(stock_tiles, source_tiles)}


def report(candidate, source, stock):
    db = imagepatch.chipdb()
    st, so, ca = (imagepatch.image_tiles(x) for x in (stock, source, candidate))
    base = tile_changes(st, so)
    allowed = Counter(int(db.grid[r][c]) for r, c in base)
    touched = tile_changes(so, ca)
    rows = []
    for (r, c), n in sorted(touched.items()):
        t = int(db.grid[r][c])
        rows.append({"tile": f"R{r + 1}C{c + 1}", "type": t, "bels": tile_bels(db, (r, c)),
                     "fuses": n, "type_in_18_input_changes": t in allowed})
    bad = [x for x in rows if not x["type_in_18_input_changes"]]
    return {
        "allowed_types": {str(k): v for k, v in sorted(allowed.items())},
        "allowed_type_bels": {str(t): tile_bels(db, next(k for k in base if db.grid[k[0]][k[1]] == t))
                              for t in sorted(allowed)},
        "source_sectors_vs_stock": [f"0x{s * SECTOR:06x}" for s in sectors(stock, source)],
        "candidate_sectors_vs_source": [f"0x{s * SECTOR:06x}" for s in sectors(source, candidate)],
        "candidate_tile_types": {str(k): v for k, v in
                                 sorted(Counter(x["type"] for x in rows).items())},
        "tiles_touched": len(rows),
        "tiles_outside_allowed_types": bad,
        "lowest_tile_row_touched": min((int(x["tile"][1:].split("C")[0]) for x in rows), default=None),
        "tiles": rows,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--stock", type=Path, help="stock FPGA image (default: from the monitor backup)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    source = MULTILANE.read_bytes()
    stock = args.stock.read_bytes() if args.stock else stock_image(len(source))
    res = report(args.candidate.read_bytes(), source, stock)
    text = json.dumps(res, indent=1)
    if args.out:
        args.out.write_text(text)
    print(json.dumps({k: v for k, v in res.items() if k != "tiles"}, indent=1))
    ok = not res["tiles_outside_allowed_types"] and "0x000000" not in res["candidate_sectors_vs_source"]
    print("tile scope", "ok" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
