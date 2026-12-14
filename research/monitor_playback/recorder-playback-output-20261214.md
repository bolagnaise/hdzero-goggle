# Recorder playback output: trace and patch plan, 14 December 2026

Offline work only. Nothing was flashed or written to the SD card.

## What probe F measured at the FPGA input

| | Live RF, transmitter on | Clip playback, transmitter off |
| --- | --- | --- |
| L5 edges per D3 period | ≈ 824,700 | 1,237,500 |
| Raster at 74.25 MHz | 1100 × 750, 90 Hz | 1650 × 750, 60 Hz |
| Data pads | all toggling | E4 and H4 high, the other 14 low |
| Frame signature | changes every frame | constant |

- **Live raster.** Neither the recorder image nor the FrSky RTK contains a
  1100/750 timing pair, so the 90 Hz live raster comes from the receiver path.
- **Playback raster.** The recorder's HX8394 descriptor holds 1650/750 (file
  offset `0x51955C`), and its type-3 parallel RGB setup programs 74.25 MHz
  with those totals. The selector stayed on the external pads in both modes,
  so the source driving those pads changes upstream of the FPGA.
- **Data word.** Reading the pads as a 16-bit bus gives one byte of `0x80`
  (C1…E4 = DIA0–7, E4 = bit 7) and one byte of `0x10` (E3…H6 = DIA9–16,
  H4 = bit 4). That is exactly YUV black (Y = 16, Cb/Cr = 128) on a BT.1120-style
  bus. The same pattern appears with the transmitter off in live mode.

**Control still needed.** Run a 60 s capture on F with the transmitter off and no
clip on the card. If it also shows 1,237,500 clocks, the receiver's idle output
could account for the 720p60 raster. If it shows a different period, or no D3,
the 720p60 raster belongs to playback, and the recorder's output reaches the FPGA.

## Why the recorder would send black

Static trace of the stock recorder (v1.2.0, SHA-256 `ccae315a…`):

| DISP component `0x2034E04C` slot | Handler | Effect |
| --- | --- | --- |
| +0x38 configure | `0x2006CC64` | type-3 check, `MDrv_MVOP_Enable` (`0x201EB508`), `MDrv_MVOP_SetInputCfg` (`0x201EB690`) |
| +0x48 stop | `0x2006CC50` | `MDrv_MVOP_SetBlackBG(1)` (`0x201EB56C`), the MVOP black-background mute |
| +0x58 process | `0x2006CFDC` | `MDrv_MVOP_SetBaseAdd(Y, UV)` (`0x201EB7BC`), wait for the base to latch, then `SetBlackBG(0)` |

Nothing in the playback setup (`0x20021A14`), file open (`0x20057750`), player
start (`0x20056318`) or display config (`0x20056D2C`) reaches MVOP enable,
base-address or black-background calls within ten call levels. Only DISP's own
handlers, the mode-switch helper `0x2003E8A8` and one base-address caller at `0x201E1CB0` call them.

The black background is cleared only inside DISP's process function, after
DISP receives a frame. If the preview pipeline is stopped on entry to
playback, the MVOP stays muted until DISP processes a playback frame. The
hardware logs show the playback frames reaching PIP1 (`0x2034F578`, 55–73
completed calls), whose processor composites through `0x2013xxxx` and
forwards. No log has yet counted DISP calls or read the MVOP mute during
playback. The October MVOP and marker tests ran in live mode. In live mode the
receiver drives the FPGA pads, so those tests could not show a change on the
LCD.

The FrSky RTK carries the same 15 MVOP driver entry points and the same
compiled HVD → DIP_S0 → TCL → PIP1 graph. The static comparison does not
show which runtime edge FrSky adds to reach its display.

## Patch plan

1. **Read-only control on F** (no flash): transmitter off, no clip, 60 s
   capture. This tells us whether the 720p60 raster comes from the recorder.
2. **Recorder diagnostic, one recorder flash** (sectors 0 and 0x80000 as in
   the October MVOP builds, with read-back; the receiver controller and FPGA
   untouched). During playback mode `0x40`, log:
   - counts of DISP configure, stop and process calls;
   - the MVOP black byte at `0x1F2C1E48` and the MVOP enabled byte
     `0x20490C15`;
   - PIP1's runtime next-component pointer (+0x98 of its output port).

   After 10 s of playback, write `SetBlackBG(0)` once. Probe F reads the FPGA
   input at the same time. A changed data word or signature means the recorder
   drives the LCD, and the mute is the gate. The builder and ARM checks reuse
   `build_mvop_black_control.py`, which has already run on hardware in live
   mode, with recovery by `--undo`.
3. **Fix, depending on step 2:**
   - If DISP never processes in playback, route PIP1 (or TCL) output to DISP
     with the native bind helper, so DISP's own process function un-mutes and
     scans decoded frames.
   - If DISP processes but stays black, clear the mute after the first base
     address latches.
   - Either way, this is one recorder flash of the observer build with
     read-back.
4. **Second gap, register `0x8D` bit 1.** In playback the receiver leaves the
   override set, because its release path at `0x6366` waits for a status of
   `0x1E` that needs RF lock. While set, the FPGA's 16 data switches take
   their forced-data inputs.
   - **Option A (preferred): an FPGA edit with today's tooling.** Make the shared
     select LUT `R39C39_F6` ignore bit 1. It is one logic-tile LUT outside
     sector 0, and only the 1.8 s source-switch override changes in live mode.
   - **Option B: a receiver patch.** Write `0x00` instead of `0x02` at
     `0x627B`, or release the override when playback starts. This changes the
     controller flash and is coupled to the UART recording commands
     (`3C 02 02 00/01`), so the risk is higher.

## Risk

The recorder diagnostic touches only recorder sectors that earlier builds have
already written and recovered. It writes one byte, the same MVOP background
write the October hardware test made 600 times with restoration. The FPGA
`0x8D` option uses today's working build path with no balancing and no sector 0.
The receiver option is the riskiest, because the controller also owns the
recording UART commands.
