# Why image B did not configure: offline analysis (2026-12-14)

Not settled. What the images show:

| Check | Stock | 18-input (boots) | A | B (failed) |
| --- | --- | --- | --- | --- |
| 2,110 frame CRCs | ok | ok | ok | ok |
| Header (68 bytes) and footer (50 bytes) | — | = stock | = stock | = stock |
| Apicula's configuration checksum (16-bit word sum) | 0x7FBE | 0x7FBE | 0x7FBE | 0x7FBE |

The footer stores 0xCDDA, not 0x7FBE, in every image including stock, so the
device either does not check that value or computes it another way; the
18-input image, with 266 frames changed, booted with the same footer. Frame
integrity and checksum therefore do not separate B from the images that boot.
"First change to sector 0" is not a cause in itself: sector 0 holds frames
0-152 (tile rows 0-3), and B is the first image to change those rows.

What does separate B: the tile types its routing passes through. The 18-input
image changed logic tiles plus a few DSP/BSRAM auxiliary and IO tiles (types
52, 63). B also sets routing fuses in tile types no working image has changed:

- PLL tiles: (9,52) and (9,54) RPLLB, (9,55) RPLLA
- the HCLK/CLKDIV tile (27,55)
- the bel-less tiles at (18,55) and (36,55), on the right edge of the DSP rows
- 30 right-edge IO tiles (column 55, types 58 and 65)
- main BSRAM and DSP tiles, more DSP/BSRAM auxiliary types

Apicula decodes these fuses as ordinary routing, and the unpacked netlist
showed nothing else changed. But its model of special tiles is the least
tested part of the chip database, and a wrong pip there (for example one that
is really clock-tree or PLL configuration) would stop the whole design,
matching what the monitor showed. No multiple-driver pattern was found: after
B, maximal-pattern multi-source muxes are the same as stock (611 vs 612, all
in logic tiles).

Next offline step, if wanted: rebuild with the router limited to tile types
the 18-input image already changed, and compare. Any such image is still
untested until flashed; recover_shared_select.py restores the 18-input image
if it fails the same way.
