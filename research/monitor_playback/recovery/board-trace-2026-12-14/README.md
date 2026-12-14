# What to photograph to trace the recorder's display output, 14 December 2026

## Photos already in the repository

- [board-photo-2026-10-21/IMG_8621-2-original.HEIC](../board-photo-2026-10-21/IMG_8621-2-original.HEIC)
  and [monitor-1R2-overview.png](../board-photo-2026-10-21/monitor-1R2-overview.png):
  one photo of the top side of board "HDZero Monitor 1R2". It shows the
  recorder, the GW2A-LV18 FPGA, the TW2865, the microSD socket and the serial pads.
- [tw2865-readable.png](../board-photo-2026-10-21/tw2865-readable.png): a close-up of the
  analog decoder.
- [playback-review-2026-12-02/fpga-marking.png](../playback-review-2026-12-02/fpga-marking.png):
  an FPGA marking crop taken from the same photo.

No photo shows the opposite side, the LCD ribbon or the traces leaving the recorder.

## What the recorder thinks it drives

The recorder's stock panel setup (`0x200877B0`) configures two outputs:

- **Parallel RGB (TTL)**: 1280×720, 1650×750 total, 74.25 MHz. The timing registers are
  `0x1F2C4448/444C/4450/4454/4490/4494`. The pad setup `0x201E27D0(20)` writes
  `0x1F203C50 = 0x10`, `0x1F203D28 = 0` and `0x1F203D2C = 0xFF`. That selects the
  RGB pad mode, so the recorder does put its RGB signals on its pins.
- **HX8394 MIPI DSI panel**: the descriptor selects "HX8394". The serial profile is
  720×1280 at 60 Hz, and 19 panel commands are sent at startup.

Today's tests show the parallel-RGB timing does not appear at the FPGA in either RF AUTO
or AV IN. The FPGA drives the LCD through five LVDS-style serializer lanes (four data and
one clock). The DSI output may go nowhere, to the LCD connector, or to a test connector.

## Pin map

No public SSC8339 ball map was found. The traces have to be followed visually:

- **Parallel RGB**: a wide group of 24 to 28 parallel traces (data plus PCLK, HSYNC,
  VSYNC and DE) leaving one edge of the recorder. Check whether this group ends at the
  FPGA, at an unpopulated footprint or connector, or nowhere.
- **MIPI DSI**: five tight differential pairs, usually short and length-matched, sometimes
  with serpentines. Check whether they reach the LCD ribbon connector or an empty footprint.
- **LCD connector**: count its pins and note which chip its traces come from.

## What to photograph

1. Both sides of the whole board, in focus, lit evenly from two sides to avoid glare.
2. A close-up of the recorder chip area on both sides, with a ruler or coin for scale.
   Include the vias and traces up to about 2 cm around the chip.
3. The LCD ribbon connector and the traces leading to it, on both sides.
4. Any empty connector or IC footprints, and any test pads near the recorder.
5. The area between the recorder and the FPGA, on both sides.
6. If a shield covers anything, a photo with it in place. Only remove it if it lifts off.

Photos are the original phone files, uncropped, with no zoom.

## Result from the photos and an HDMI test, 14 December 2026

Ben sent nine top-side photos of a board marked **HDZero Monitor 1R3**. They are in
`photos/` and are not committed. Beside the TW2865 sits an **ITE IT66121FN** HDMI
transmitter, with a parallel RGB/YUV input. It feeds the mini-HDMI socket on the
bottom edge. The SSC8339D is a QFP in the lower left.

Test: the vertical-total build from `../vtotal-native-2026-12-14` was installed. The
monitor's mini-HDMI was connected to a TV, the card was in, the transmitter was off,
and the monitor booted into RF AUTO playback. The TV showed the same picture as the LCD:
grey, with the OSD and RF AUTO. It went black for 1 to 2 s at about 10 s and again at
about 25 s. Those are the two points where the build changes the recorder's vertical
blanking and reruns the native panel setup. With HDMI disconnected, nothing changed on
the LCD at those points.

The HDMI output is the recorder's parallel-RGB output. The recorder's display shows the
monitor's own picture, including the OSD, which is consistent with showing its capture
input rather than the decoder's frames. The LCD is driven by the FPGA, not by the
recorder.

## Continuity check: the IT66121 is not wired to the recorder, 14 December 2026

After HDMI runs 1–5 left the TV unchanged ([hdmi-frame](../hdmi-frame-2026-12-14/README.md)),
Ben checked continuity with the board unpowered. The probe was on IT66121FN pin 51, which
is PCLK (the pixel-clock input), on the edge carrying the video inputs (pins 36–61 per the
[datasheet](https://dl.radxa.com/rock_pro/docs/hw/ds/IT66121FN_Datasheet_v0.99_NoRestriction_.pdf)),
and on neighbouring legs. He swept all four sides of the SSC8339D. The meter showed no beep
and no measurable resistance.

The HDMI transmitter's pixel bus is therefore not connected directly to the recorder.
Most likely it comes from the FPGA, a BGA that cannot be probed. This replaces the earlier
conclusion above that "the HDMI output is the recorder's parallel-RGB output". The TV
blinks during the vtotal tests are better explained by the FPGA reacting to the
recorder's timing change than by the recorder painting the HDMI picture. Making playback
visible therefore depends on the FPGA's video input selection
([selector-register](../selector-register-2026-12-09/README.md), register `0x8D` bit 0),
not on the recorder's display engines.

## Continuity check: the TW2865 encoder input is not wired to the recorder

With the board unpowered, Ben probed the TW2865's left edge, between the silkscreen
ticks 45 and 55. That covers the encoder data inputs ED[7:0] (pins 45–52) and ENCLK
(pin 54), per the [TW2865 datasheet](https://www.renesas.com/en/document/dst/tw2865-datasheet).
Each pin was checked against all four sides of the SSC8339D, and none beeped. The
recorder therefore drives neither the HDMI transmitter nor the analog encoder input
directly. The only remaining candidate destination for the recorder's parallel output is
the FPGA (BGA), most likely its 18-input external video group.
