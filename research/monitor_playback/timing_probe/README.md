# L5 timing and frame-signature diagnostic (working image F, FPGA version 0x3C)

## Result (2026-12-14): image F measures, installed on the monitor

Image F (`fpga-timing-probe-f.img`, SHA-256 `b2ac537d…6050f3`, version reply
`0x3C`) boots and its counters run. It is variant B's reduced logic (frame
period, frame signature, frame and window sequence) placed only in logic
tiles outside FPGA flash sector 0, with no histogram balancing, and with the
13 L5 row-branch fuses its flip-flops need. Installed with
`install_timing_probe.py --variant F` (8 sectors 0x010000-0x080000, read back);
`--variant F --undo` returns the 18-input image.

| | Live RF, transmitter on | SD playback, transmitter off |
| --- | ---: | ---: |
| Reference clock (windows × 4,095) | 27.00 MHz | 27.00 MHz |
| L5 edges per D3 period | ≈ 824,700 (824,688-827,076) | **1,237,500** (97 % of reads) |
| Format that period matches at 74.25 MHz | 1100 × 750, 90 Hz | 1650 × 750, CEA 720p60 |
| Frame signature | different every frame | one value 98 % of reads |
| Data pins | all toggling | flat (E4, H4 high) |
| Capture | [capture-f-live-rf-20261214.json](capture-f-live-rf-20261214.json) | [capture-f-playback-20261214.json](capture-f-playback-20261214.json) |

**L5 is 74.25 MHz in both modes.** The frame-sequence counter (`fseq`) only
advances on D3 edges while the readout is not frozen (`upd_f = d3r & ~frz2`),
and the capture holds the pointer inside 0xE0-0xEF for about 32 of every
52 reads, so it counted about 40 % of frames (23.9 and 35.9 per host second).
An earlier version of this section multiplied those counts by the period and
reported ≈ 29.6 MHz; that was wrong. The window counter is not gated by the
freeze, so the 27.00 MHz reference stands. Live RF at 90 Hz agrees with the
independent USB D3 phase test (score 0.9998 at 90 Hz in both visible boots).

Playback switches the FPGA input from the live 1100 × 750 90 Hz raster to
1650 × 750 at 60 Hz, the timing the recorder's startup code programs for its
parallel RGB output, with constant data. That fits the recorder's output
reaching the FPGA while sending a flat colour. 1650 × 750 is also standard
720p60, so a no-RF, no-clip capture is needed to exclude a receiver idle
raster. A few short D3 periods (84k-620k) appear in bursts during playback.

The capture tool's coherence check assumed the readout stays frozen between
its two bursts; the slave's pointer auto-increments, so reading 0xEF leaves
it at 0xF0 and releases the freeze. Each burst is one snapshot; the check now
requires the second to be a consistent later state
(`route/capture_usb_video_lanes.py`).

### How the earlier images failed (all recovered with recover_shared_select.py)

| Image | Content | Result |
| --- | --- | --- |
| B `0x2E` | reduced logic, all tile types, sector 0, balancing | blank |
| C `0x2F` | B in logic tiles only, no sector 0 ([rebuild-c-20261214.md](rebuild-c-20261214.md)) | blank |
| T `0x2C` | one L5 flip-flop + LUT, 17 balancing fuses (unused outputs) | boots |
| D `0x2C` | C without the 8 reply-LUT edits | blank |
| N `0x2C` | D's 8,176 balancing fuses + 8,176 offsets, no logic ([balance_only.py](balance_only.py)) | blank |
| E `0x2F` | C's logic, no balancing (bit-count checksum changes) | boots, counters stay 0 |
| F `0x3C` | E plus L5 row branches ([clock_trace.py](clock_trace.py)) | boots, measures |

- Balancing with "unreachable" rows (stock LUT rows behind inputs Apicula
  shows as VCC/VSS) stops the FPGA from configuring; those inputs are
  probably zero-fuse default wires, not constants. The footer checksum is not
  checked: E and F boot with a changed bit-column histogram. Use
  `build.py --balance none`.
- E's flip-flops had no clock: `fabric.py` took the L5 class from the chip
  database's node names, but the GT→GBO row branch is fused on only where
  stock L5 flip-flops sit ([probe-clock-fault-20261214.md](probe-clock-fault-20261214.md)).
  `--clock-branches` turns it on; `clock_trace.py` follows every probe CLK
  pin through the unpacked netlist to `R31C28_F1`.
- New checks: [tile_scope.py](tile_scope.py) (tile types and sectors),
  [image_checks.py](image_checks.py) (frame CRCs, header/footer, checksum,
  multi-source muxes), [clock_trace.py](clock_trace.py).

Build F: `PYTHONHASHSEED=0 TIMING_PROBE_VARIANT=F python3 build.py SOURCE.img
SOURCE.v fpga-timing-probe-f.img --plan plan-f.json --scope logic --balance none
--clock-branches`. Firmware images stay local, not in this branch.

## Original design notes (A 0x2D, B 0x2E)

> Images A and B did not configure (see above); do not install them.

**Built and verified offline only. It has not been flashed or run on the monitor.**
This image adds the measurement named at the end of
[Recorder output and FPGA input clock](../README.md#recorder-output-and-fpga-input-clock).
It counts L5 clock edges against an independent clock, times C2 and D3 in the
L5 clock domain, and keeps a signature of the 16 captured data inputs for each
frame. The USB slave at `0x65` serves the results at `0xE0`–`0xEF`.

| Item | Value |
| --- | --- |
| Source image | installed 18-input diagnostic, SHA-256 `53e077eb…1171dd` |
| Candidate image | `fpga-timing-probe.img`, 907,418 bytes, SHA-256 `df66aeeb3e5e135a9a8dfa6554e57110f8f31d74d7440cd37861747c52d10a3f`; kept with the local research files, not in this branch |
| Candidate image B | `fpga-timing-probe-b.img`, 907,418 bytes, SHA-256 `1ed4f4fa410fae762c4d80ec83ad41e1057ce28ec92dc0e85ee5e1080904200f`; also kept locally |
| Version register `0xFF` | `0x2D` (was `0x2C`) |
| Unchanged registers | `0xC0`–`0xD1` lanes, `0xFE` marker, `0x8D` route byte, all stock settings |

## Reduced variant B (version 0x2E)

`TIMING_PROBE_VARIANT=B` builds the reduced first step: frame period, frame
signature, frame sequence and the reference window count. It leaves out
`l5_per_window`, `c2_active` and `c2_runs`. Those registers read `0x00`, which
decodes as `None`. Version `0x2E` sets bit 1 instead of bit 0, so the capture
tool can tell the two images apart.

| Item | A (`0x2D`) | B (`0x2E`) |
| --- | ---: | ---: |
| Flip-flops (L5 + reference) | 251 + 16 | 144 + 16 |
| Lookup tables | 238 | 155 |
| Routed connections | 999 | 658 |
| Fuses changed | 22,382 | 15,356 |
| SHA-256 | `df66aeeb…2d10a3f` | `1ed4f4fa…0904200f` |

Without `l5_per_window`, B gets the L5 frequency from the frame rate instead:
the capture tool unwraps `frame_sequence` against host time and multiplies by
the median `d3_period` (`l5_hz_from_frames`). That assumes D3 marks one frame,
which A can check independently. `window_sequence` still measures the
reference clock. B's full digest and results are in
[build-summary-b.json](build-summary-b.json).

## Registers

Read the bank in one burst, `0xE0` to `0xEF`, with nothing else in between.
While the register pointer is anywhere in `0xE0`–`0xEF` the readout latches stop
updating, so a burst is one snapshot. Reading any other register releases them.
The capture tool reads the bank twice per round and reports any difference.

| Register | Name | Width | Meaning |
| --- | --- | ---: | --- |
| `0xE0` | frame_sequence | 8 | D3 rising edges, modulo 255 |
| `0xE1`–`0xE3` | l5_per_window | 24 | L5 edges in the last window of 4,095 reference-clock cycles |
| `0xE4`–`0xE6` | window_sequence | 24 | Windows completed since power-up |
| `0xE7`–`0xE9` | d3_period | 24 | L5 edges between the last two D3 rising edges |
| `0xEA`–`0xEB` | c2_active | 16 | L5 edges in the last complete C2 high run |
| `0xEC`–`0xED` | c2_runs | 12 | C2 high runs that started in the last frame |
| `0xEE`–`0xEF` | signature | 16 | MISR of the 16 data inputs on each L5 edge with C2 high, over the last frame |

Values are least significant byte first. The counters are linear-feedback
shift registers, which need no carry chains. [timing_probe_bank.py](../route/timing_probe_bank.py)
turns them back into counts. A register that has never latched a value decodes
as `None`.

For 720p60 at 74.25 MHz, as the recorder firmware programs it, the expected
values are `d3_period` 1,237,500, `c2_active` 1,280 and `c2_runs` 720. The
reference clock is the I2C slave's own clock, long wire `LB01`. Its source and
frequency are unknown. `window_sequence` against host time measures it:
the capture tool reports windows per host second, the reference frequency
(× 4,095) and the L5 frequency this implies. Over a one-minute capture,
millisecond errors in host timestamps amount to less than 0.01%.

The signature uses the same 16 inputs as port A of the capture RAM
(DIA0–DIA7, DIA9–DIA16), clocked by L5 and qualified by the registered C2. A
still picture gives the same signature on every frame, and so does a blank
raster. A changing signature shows changing data; matching the clip needs the
clip's frames, or a comparison against the no-clip and visible-RF controls.

## How it was built

There is no source design for the vendor image, so the logic is added by
setting configuration fuses in otherwise unused fabric, as for the 18-input
image. The steps:

1. [design.py](design.py) is the logic: 238 lookup tables and 267 flip-flops.
   A 12-bit counter on the reference clock toggles a gate every 4,095 cycles.
   Everything else is clocked by L5, behind a two-stage synchroniser.
2. [fabric.py](fabric.py) finds free slices in the installed image: 166 on the
   L5 clock network (reached through existing global-clock taps, so the clock
   tree is unchanged) and 18 on `LB01`. It excludes 141 free lookup-table
   positions whose output is the default input of a used pin nearby: those
   read as constant 1 today and must stay that way.
3. [build.py](build.py) places the cells and routes 999 connections through
   routing that nothing uses. Flip-flops that only copy a signal take it on
   their SEL input, leaving their lookup table empty.
4. Eight existing reply-path lookup tables each had an input whose value they
   ignored. That input now carries one bit of the bank. The new truth table
   equals the old one whenever that bit is 0. Bit 0 also sets the version to `0x2D`.
5. [fuses.py](fuses.py) converts this to fuses. The image's footer holds a
   checksum whose algorithm is unknown, so, as for earlier images, every bit
   column keeps the same number of ones (first 1,342 frames and all frames,
   both byte orders). The added logic sets more fuses than it clears; the
   difference is taken from lookup-table rows that can never be selected
   (an input wired to VCC or VSS) and from lookup tables whose output nothing
   uses. Frame CRCs are recomputed; header and footer are unchanged.

## Reproduce

The model tests need only Python 3:

```sh
python3 -m unittest test_design
```

Building and verifying need Apicula 0.36, the unpacked netlist of the
installed image, and the local research tree that holds
`build_panel_marker.py` and `recovery/selector-register-2026-12-09`. These are
not in this branch. With them, in a fixed hash seed (`PYTHONHASHSEED=0`):

```sh
python3 build.py SOURCE.img SOURCE.v fpga-timing-probe.img --plan plan.json
# variant B: TIMING_PROBE_VARIANT=B for every step, writing fpga-timing-probe-b.img and plan-b.json
python3 unpack_image.py fpga-timing-probe.img candidate
python3 verify_fabric.py SOURCE.v candidate.v plan.json
python3 verify_logic.py candidate.v plan.json
python3 verify_replies.py candidate.v stock-register-scan.json plan.json
```

[plan.json](plan.json) records every placement, route, injection and
neutrality change.

## Verification

All checks run on the candidate after unpacking it with Apicula, not on the
design. Results are in [build-summary.json](build-summary.json).

- [verify_fabric.py](verify_fabric.py): every placed cell has its planned truth
  table, clock, enable and input drivers; the eight reply injections are wired
  as planned; every neutrality change touches only unreachable rows or unused
  outputs; and every other used cell of the source keeps its kind, parameters
  and drivers.
- [verify_logic.py](verify_logic.py) reads the added logic back from the
  unpacked netlist and simulates it with two unrelated clocks: two rasters,
  freeze and release, and L5 without video. Each decoded value matches.
- [verify_replies.py](verify_replies.py) replays I2C reads through the USB slave
  logic of the candidate (the same replay as the 18-input image). Every register
  outside the bank matches the source, `0xFF` reads `0x2D`, the lanes follow
  their inputs, and `0xE0`–`0xEF` return the bits held in the readout latches
  for random contents.
- `python3 -m unittest test_design` (model) and `../route/test_route.py`
  (capture tool) pass.

## Limits

- No timing analysis exists for this device in the open tools. The longest new
  connection uses 10 routing hops. 74.25 MHz leaves 13.5 ns per cycle; the
  counters and the signature are one lookup table deep, but this is unverified.
- The C2 and data inputs are the existing capture registers, so the probe sees
  what the capture RAM would see, after the clock-polarity latch at `R14C45_Q0`.
- Unpacking and replay use Apicula's model of the device. They cannot prove
  that the device loads the image or that the footer checksum is not checked
  some other way. The installed 18-input image was built the same way and runs.
- The reference clock may not be independent of L5 if both derive from one
  oscillator. Comparing against host time settles that.

## Flash step (not done)

The FPGA image starts at offset 0 of the FPGA's own flash chip. Compared with
the installed 18-input image, nine 64 KiB sectors differ, `0x000000` to
`0x080000` ([build-summary.json](build-summary.json)); image B differs in the
same nine. The 18-input install changed `0x010000`–`0x080000`. This one also
rewrites sector 0, which holds the start of the image, so an interrupted write
there leaves no loadable image until it is finished or undone.

[install_timing_probe.py](install_timing_probe.py) does it, variant B by
default (`--variant A` for the full image). It has not been run on the monitor.

```sh
python3 install_timing_probe.py                  # offline: images, backup, sector plan
python3 install_timing_probe.py --check          # read-only USB: chips, recorder, sector states
python3 install_timing_probe.py --install --confirm 1ed4f4fa410f
python3 install_timing_probe.py --undo           # back to the 18-input image
python3 install_timing_probe.py --install --resume --confirm 1ed4f4fa410f  # after a lost connection
```

Before any erase it:

- checks both images' SHA-256, and that the stock backup plus the 18-input
  image gives the installed FPGA flash recorded at its install (`7685e89f…`);
- identifies all three flash chips by ID and unchanged content;
- reads three recorder sectors and requires the recorder observer build;
- reads all nine FPGA sectors, each of which must hold the installed or the
  probe image. Anything else stops the run with nothing written.

It then erases, programs and reads back every page, one sector at a time. The
controller and recorder are only read. If a write fails, the sectors already
written in that run are put back from what was read before. If the connection
is lost so that this rollback fails too, `--check` shows the sectors as
"interrupted write", and `--resume` with `--install` or `--undo` finishes them
(it accepts a sector only if every page is blank or matches one of the two
images). The last resort is the stock physical backup
(`restore_flash_macos_direct.py`). Its write path has only been simulated, and
it would also return the recorder to its October state.

[test_install_timing_probe.py](test_install_timing_probe.py) runs all of this
against a simulated flash holding the real images: install, retry, undo,
failure mid-sector with rollback (install and undo), a lost connection with
failed rollback then resume either way, unknown content, a wrong recorder and
a wrong image. It needs the local research tree and skips without it.

Then capture with:

```sh
python3 ../route/capture_usb_video_lanes.py --timing-probe --duration 60
```
