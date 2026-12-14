# Receiver control of the FPGA video selector, 14 December 2026

The continuity checks ([board-trace](../board-trace-2026-12-14/README.md)) show that the
recorder drives neither the IT66121 HDMI transmitter nor the TW2865 encoder input. Its
video can reach a screen only through the FPGA. FPGA register `0x8D` bit 0 chooses between
the 18 external input pads and the internal path
([selector-register](../selector-register-2026-12-09/README.md)). This note works from the
decoded receiver (DM5680 8051) images in
[mcu-route-analysis](../mcu-route-analysis-2026-10-08/README.md).

## HDZero receiver writes to `0x8D` (physical backup addresses)

All three go through the I2C writer `0x7846`, to device `0x64`.

| Site | Value | Context |
| --- | --- | --- |
| `0x5E0A` | `0x10` | LCD pixel gate on (bit 4), selector bit 0 = 0 |
| `0x627B` | `0x02` | Source-state update `0x5F26` when the saved flag (R7) is non-zero |
| `0x62A1` | `0x00` | The same routine when the flag is zero |

None of the writes sets bit 0. The stock receiver never selects the external pads.

## No command channel from the recorder

The FrSky SkyVision receiver image has a serial host protocol: ten `CC 33 …` packet
builders that write to SBUF. Its command dispatcher at `0x847C` includes command `0x0D`
(`0xA1C7`), which stores bit 0 of its argument at XRAM `0x1528` and replies with
`CC 33 03 8D <value>`. FrSky's receiver therefore has a serial command tied to `0x8D`. It
never writes `0x8D` over I2C; its only `0x8D` byte is in that reply.

The HDZero receiver has no `CC 33` packets and a single SBUF write. Nothing shows the
HDZero recorder telling the receiver that playback is active, so a receiver change cannot
follow playback on its own.

## Smallest discriminating test

One byte in the source-state routine changes a stock selector write to set bit 0. For
example, `0x00` → `0x01` at the `0x62A1` path, which is the normal flag-zero case; the
flag-one path and `0x10` init write may need the same.

The FPGA would then show its external pads continuously, live view included. If those
pads carry the recorder's output, the screen should show the recorder's picture: the
playback clip once playback starts, otherwise the recorder's grey or startup output.
This answers what feeds the external pads, using a stock FPGA image and the stock
recorder.

Constraints:
- The receiver image lives in the DM5680 controller flash. This is the flash recovered
  today through the shared chip select. Its backup and the `recover_shared_select.py`
  restore path exist, but this flash is the most delicate target on the board.
- The image is stored bit-permuted (`post_script.py`). A patch must be re-encoded, and
  the controller's checksum or header, if any, must be identified before any write.
- If the result works, a usable version needs a trigger. With no recorder link, that
  would be a receiver-side control such as a menu item or button combination that
  toggles bit 0.
