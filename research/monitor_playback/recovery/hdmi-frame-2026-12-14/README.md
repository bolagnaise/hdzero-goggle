# Recorder HDMI decoded-frame tests, 14 December 2026

The recorder's parallel-RGB output drives the IT66121 HDMI transmitter
([board-trace](../board-trace-2026-12-14/README.md)). During RF AUTO playback, the
TV shows the same grey picture as the LCD, with the OSD. These tests move the
recorder's MVOP scanout onto the decoded PIP1 frames: 1280×720 YUYV, Y address at
`0x2064C528 + 0x28`, frame information at `0x2064C5F0`. Each test runs from 44 to
15 steps of the playback hold and logs to `SD:\PB.BIN`.

| Run | Change | Log | TV |
| --- | --- | --- | --- |
| 1 | `SetBaseAdd(Y, Y, 1, 1)` every 0.5 s | Frames were present: four buffers, all 1280×720. A wrong check (`BUF+0x64 == FI`) rejected every frame, and the MVOP base stayed at `0x35B800`. | No change |
| 2 | Run 1 without the wrong check | The MVOP base moved to `0x84E000`, then `0x8F7200` (CPU `0x24270000` and `0x247B9000`, decoded frames), and was restored at 14 steps. The state word stayed `0x01000101` (black shadow on). | No change |
| 3 | Run 2, plus native `SetBlackBG(0)` after the first switch and `SetBlackBG(1)` before restoring | The black-background byte went to 0, the state word to `0x00000101`, and the base was on decoded frames. Both were restored at 14 steps. | No change |
| 4 | Run 3 without the final MVOP restore. Steps 38–33 clear the scaler GOP enable (`0x1F2C2800` bit 0); steps 26–21 clear the GOP GWIN0 control (`0x1F246A00` bit 0). Both are written back afterwards. | The MVOP was un-muted and on decoded frames. `0x1F2C2800` read back 3 after the clear, so the write did not take. `0x1F246A00` went from 0x91 to 0x90 and back. From the second snapshot on, the PIP1 buffer address stayed at `0x247B9000`. | No change |
| 5 | No layer writes. Before the playback request, with the mode idle, `AHC_SetDisplayOutputDev(2, 0)` selects the SDK HDMI device. The hold only reads. | The switch returned 1. The output byte went to 5 and the display configuration took mode 6 (HDMI). The PIP1 buffer address stayed 0 for the whole hold, so no decoded frames reached PIP1. GWIN0 read 0x90, MVOP stayed muted at `0x35B800` and the scaler mux read 0. | No obvious change; one black flash at about 45 s |

The MVOP was un-muted and scanning decoded frames for 15 s, and the HDMI picture did
not change. MVOP is therefore not the visible layer on the recorder's HDMI output, or
an opaque layer covers it. The grey picture with the OSD comes from another engine,
probably the capture path through the scaler, the display engine or a GOP layer.

Sub-folders `run1`, `run2` and `run3` hold each run's source, package and SD log. The
installed recorder image is run 3. `run3/install_frame.py --undo` restores the observer.

Run 5 shows that the native HDMI device and display mode 6 do not change the TV picture either, and in that mode PIP1 receives no frames. Across runs 2–5 the TV picture did not respond to the MVOP base or mute, the GOP window or the SDK output device. Its only responses were to the recorder's panel vertical-timing writes (vtotal tests) and the black flash at about 45 s in run 5, which is around when the hold ends. Before more recorder display experiments, the IT66121's parallel video input should be traced on the board, to show whether it comes from the recorder or from the FPGA.
