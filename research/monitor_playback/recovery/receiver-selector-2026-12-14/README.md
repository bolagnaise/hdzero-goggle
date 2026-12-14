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

## Build: receiver selector test

`build.py` changes one byte in the controller image: the immediate at `0x6288`
(`mov A,#02h` → `mov A,#01h`, encoded `0x04` → `0x80`). The routine at `0x61D2` writes this
value to `0x64:0x8D` when its saved flag is set. In the 14 December route capture
(`../selector-register-2026-12-09/usb-video-readback/route-state/timing-20261214-01`), that
held for the whole no-RF playback boot: 6,661 consecutive reads of `0x02`. In live RF the
register was cleared to `0x00` about 1.8 s after being set.

With the patch, the no-lock state selects the FPGA's external pads with the bit-1 override
clear. RF live view (`0x00`) and the startup write (`0x10`) are unchanged.

| Image | SHA-256 |
| --- | --- |
| Backup | `fb35263f…` |
| Candidate | `486bcbe9…` |
| Sector 0, backup | `89bf8b70…` |
| Sector 0, candidate | `1949d5b7…` |

Only controller sector 0 differs.

`install_receiver.py` writes controller sector 0 only:

1. Reads all 1 MiB.
2. Accepts only the backup or the candidate.
3. Refuses if the FPGA selection shows the shared-select ID.
4. Saves the pre-write flash.
5. Writes and reads back every page.
6. Checks the full flash hash.

`--undo --confirm UNDO` restores the backup. `test_install_receiver.py` covers install,
reinstall refusal, undo, unknown-flash refusal and unconfigured-FPGA refusal against
simulated flash.

The earlier FPGA replay (`../selector-register-2026-12-09/verification.json`) covers a
write of `0x01`: selector latch 1, LCD gate 0.

Expected effect when the transmitter is off: the LCD and HDMI show whatever drives the
18 external pads, possibly the recorder's output and so the clip during playback. A
black, grey or garbled screen would mean those pads are fed by something else or are
idle. Source changes briefly pass through the no-lock state, so they may flash briefly.
Not flashed.

## Result (14 December, flashed)

The receiver change was installed and verified (`486bcbe9…`; pre-write copy
`backup-install-20261214T214835.bin`, kept local).

- **No card, transmitter off:** in RF AUTO the screen alternated between the full grey screen
  and a 4:3 picture with black side bars and nothing inside it.
- **SD boot, recorder on run 5:** the same. Playback was accepted, but run 5 sends no decoded
  frames, so this boot alone settles nothing.
- **SD boot, recorder back on the observer build:** the same. The 4:3 area stayed empty.
  Playback was accepted (`0x7 = 1`).

Setting selector bit 0 visibly switches the LCD to the FPGA's external input. That input is a
4:3 standard-definition frame, which fits the analog decoder path. While the recorder is playing
a clip, that input carries no picture. Together with the continuity results (no recorder leg
reaches the IT66121 or the TW2865 encoder inputs), the recorder's video does not reach the
panel through this selector. Undo: `install_receiver.py --undo --confirm UNDO`.
