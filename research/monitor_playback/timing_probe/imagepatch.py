"""Set fuses in the native HDZ3581 FPGA image and repair its per-frame CRCs."""
import importlib.resources
import struct
import sys
import tempfile
from pathlib import Path

from apycula.bslib import read_bitstream
from apycula.chipdb import load_chipdb, tile_bitmap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_panel_marker as native  # noqa: E402

DB = None


def chipdb():
    global DB
    if DB is None:
        DB = load_chipdb(importlib.resources.files("apycula").joinpath(native.CHIPDB_RESOURCE))
    return DB


def image_tiles(raw):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "image.fs"
        path.write_text(native.raw_to_fs(raw))
        bitmap, _, _, extra = read_bitstream(str(path))
    if extra:
        raise ValueError("Unexpected extra configuration slots")
    return tile_bitmap(chipdb(), bitmap, empty=True)


def bit_offset(row, col, local_row, local_col):
    """Return byte offset and mask of a tile fuse in the native image."""
    x, y = native.tile_origin(chipdb(), row, col)
    frame = y + local_row
    source_col = native.BITMAP_BITS - 1 - (x + local_col)
    offset = native.HEADER_BYTES + frame * native.FRAME_BYTES + source_col // 8
    return frame, source_col, offset, 1 << (7 - source_col % 8)


def apply(raw, changes):
    """changes: {(row, col): {(local_row, local_col): value}} with 0-based tiles."""
    native.validate_geometry(raw)
    if native.crc_rows(raw) != native.stored_crc_rows(raw):
        raise ValueError("Source frame CRCs do not match")
    out = bytearray(raw)
    frames = set()
    records = []
    for (row, col), bits in sorted(changes.items()):
        for (lr, lc), value in sorted(bits.items()):
            frame, scol, offset, mask = bit_offset(row, col, lr, lc)
            previous = int(bool(out[offset] & mask))
            if previous == value:
                raise ValueError(f"Fuse already {value} at R{row+1}C{col+1} {lr},{lc}")
            out[offset] ^= mask
            frames.add(frame)
            records.append((row, col, lr, lc, previous, value, frame, scol))
    crc = native.crc_rows(bytes(out))
    for frame in frames:
        struct.pack_into("<H", out, native.HEADER_BYTES + (frame + 1) * native.FRAME_BYTES - 8,
                         crc[frame])
    out = bytes(out)
    if native.crc_rows(out) != native.stored_crc_rows(out):
        raise ValueError("Generated frame CRCs do not match")
    if out[:native.HEADER_BYTES] != raw[:native.HEADER_BYTES] or \
            out[-native.FOOTER_BYTES:] != raw[-native.FOOTER_BYTES:]:
        raise ValueError("Header or footer changed")
    return out, records
