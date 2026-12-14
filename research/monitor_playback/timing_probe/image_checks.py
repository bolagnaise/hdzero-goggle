"""Integrity checks that compare a candidate FPGA image with stock and the 18-input image.

- every frame CRC matches the frame data
- header and footer bytes equal the 18-input image's
- Apicula's configuration checksum (16-bit word sum) equals the 18-input image's
- routing muxes with more than one maximal source pattern set (a possible
  multiple-driver) are no more than in the 18-input image, and none is new
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from apycula import bitmatrix
from apycula.bslib import read_bitstream

import imagepatch
import tile_scope

native = imagepatch.native


def bitmap(raw):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "image.fs"
        path.write_text(native.raw_to_fs(raw))
        bm, _, _, _ = read_bitstream(str(path))
    return bm


def checksum(raw):
    bs = bitmatrix.packbits(bitmatrix.fliplr(bitmap(raw)))
    return int(bitmatrix.bsum(bs[0::2]) * 256 + bitmatrix.bsum(bs[1::2])) & 0xFFFF


def multi_source(tiles):
    """{(row, col, dest)} whose set fuses fully match two or more maximal source patterns."""
    db = imagepatch.chipdb()
    out = set()
    for (r, c), tb in tiles.items():
        tb = np.asarray(tb)
        for dest, srcs in db[r, c].pips.items():
            hit = [frozenset(b) for b in srcs.values() if b and all(tb[x][y] for x, y in b)]
            maximal = {h for h in hit if not any(h < o for o in hit)}
            if len(maximal) > 1:
                out.add((r, c, dest))
    return out


def run(candidate, source, stock):
    res = {}
    for name, raw in (("stock", stock), ("18-input", source), ("candidate", candidate)):
        res[name] = {"frame_crcs_ok": native.crc_rows(raw) == native.stored_crc_rows(raw),
                     "checksum": f"0x{checksum(raw):04X}"}
    res["header_footer_equal_18_input"] = (
        candidate[:native.HEADER_BYTES] == source[:native.HEADER_BYTES]
        and candidate[-native.FOOTER_BYTES:] == source[-native.FOOTER_BYTES:])
    ms = {n: multi_source(imagepatch.image_tiles(x))
          for n, x in (("stock", stock), ("18-input", source), ("candidate", candidate))}
    res["multi_source_muxes"] = {n: len(v) for n, v in ms.items()}
    new = sorted(ms["candidate"] - ms["18-input"])
    res["multi_source_new_vs_18_input"] = [f"R{r + 1}C{c + 1} {d}" for r, c, d in new]
    res["ok"] = (all(res[n]["frame_crcs_ok"] for n in ("stock", "18-input", "candidate"))
                 and res["header_footer_equal_18_input"]
                 and res["candidate"]["checksum"] == res["18-input"]["checksum"]
                 and not new)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--stock", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    source = tile_scope.MULTILANE.read_bytes()
    stock = a.stock.read_bytes() if a.stock else tile_scope.stock_image(len(source))
    res = run(a.candidate.read_bytes(), source, stock)
    text = json.dumps(res, indent=1)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
