# RF AUTO readback

Use a single HDZ3581 with the 18-input diagnostic, macOS, Python 3.9+ and libusb 1.0. Close other programmer tools. The reader releases the flash target and configures the CH341 for 100 kHz I²C. It only sends register pointers followed by one-byte reads. It never writes settings or programs flash.

From this directory, run the offline checks without hardware.

```sh
python3 -m unittest -v test_route
```

The tests use a simulated transport and validate the saved replay cases. To regenerate those cases with locally unpacked, trusted Verilog files, run `python3 verify_route_replies.py pinned-stock.v pinned-multilane-candidate.v`. The input hashes are in the [saved report](../evidence/native-reply-verification.json). Firmware and unpacked netlists are excluded.

## Compare two sessions

Keep the camera, transmitter, channel and RF AUTO selection unchanged. Record LCD visibility separately for each condition. Arm each command before connecting the monitor for that run. Power down and disconnect the monitor before changing the SD card. Keep it connected and powered throughout each 45-second capture.

```sh
python3 watch_route_boot.py sd-out.json --sd out
python3 watch_route_boot.py sd-in.json --sd in
python3 analyze_route_capture.py sd-out.json sd-in.json > comparison.json
```

The watcher waits for a new USB session and FPGA version `0x2C`. Use `--accept-present` for an already connected monitor. That option can miss startup. The SD label and RF mode are operator inputs. The Mac cannot infer either from the USB bridge. The comparison requires distinct USB sessions, matching lane order and valid marker and version reads. It reports settings changes separately because settings can initialize during boot.

Each round samples 18 pads sequentially, then marker `0xFE`, then route `0x8D`. All three route bits come from the same byte. The other reads have individual timestamps relative to capture start. Compare seconds 30–45 and inspect transitions separately. The activity screen counts a live signal when at least 10 of the 14 RF-responsive pads sample high at least 10% of the time for two consecutive seconds. This is a proxy for input activity. It cannot establish frame content, RF lock or a visible picture.

For a short check without the watcher, use `python3 capture_usb_video_lanes.py --include-route-state --rounds 128`. This prints a report even if settings changed during the run, in which case the command exits with status 1.

## Reproduce the bit 1 trace

New route captures include a `data_override` high count. The original comparison script preserves its two-bit mask for reproducibility. The [bit 1 trace](trace_bit1.py) reads the full saved bytes, including those in older captures. The unit tests recalculate the three boot measurements and evaluate all 16 rows of each saved data LUT without firmware.

For a full offline replay, use trusted local inputs. Unpack the stock v1.2.0 and installed diagnostic images with Apicula 0.36, device GW2A-18C, package UBGA324 and `PYTHONHASHSEED=0`. The two Verilog hashes are in the [report](../evidence/bit1-trace.json). The receiver arguments are decoded 8051 images, with code offset zero at file offset zero. Firmware, device backups and generated Verilog stay local.

```sh
python3 trace_bit1.py pinned-stock.v pinned-multilane-candidate.v \
    physical-5680-decoded.bin public-5680-decoded.bin | diff - ../evidence/bit1-trace.json
```

The stock FPGA image SHA-256 is `8a2e602f9f922af7dd293dcc37e1e20e8eece36bb010badef072603acabcdbdb`. The [installation record](../evidence/run-metadata.json) identifies the diagnostic image. A separate unpack without the fixed hash seed changed generated alias names and file digests. The original 108 replay results and the bit 1 bank and checks matched across both unpacks.

## Reproduce the recorder UART trace

[Replay results](../evidence/recorder-uart.json) · [Interpretation](../README.md#receiver-to-recorder-serial-command)

Run from this directory with Unicorn 2.1.4 and trusted local images. Supply the decoded bench receiver, stock v1.2.0 recorder and the recorder with the timing-clip observer, in that order. The script checks selected receiver instructions and pins both ARM images by SHA-256. It runs offline without opening USB or a serial port.

```sh
uv run --no-project --with unicorn==2.1.4 python trace_recorder_uart.py \
    physical-5680-decoded.bin stock/8339.img observer/8339.img > replay.json
diff -u ../evidence/recorder-uart.json replay.json
```

The ARM load base is `0x1FFFB000`. The harness runs the UART 3 configuration copy and injects one byte per interrupt fragment. It runs the callback, receive queue, frame parser and reply builder. The transmit driver is intercepted at entry. The protocol checks cover every payload byte, all four internal splits of the flag-1 frame, a bad checksum, consecutive commands and three synthetic filesystem status cases.

Each of the 16 scenarios per image starts fresh. The harness registers the timer callbacks, initializes the UI table and then exercises one callback or the SD-ready call site. It models the UI in state 1 for the record and SD cases and state `0x1C` for the idle cases. The separate storage status word starts at zero to exclude a competing stop condition. File index selection normally succeeds and metadata type defaults to 2. Configuration byte `+0x0D` is 1 to skip an optional `0x63` request.

The script intercepts the media dispatcher at `0x20022D60`, records its argument and returns success. It captures probe logging arguments before file I/O. Storage, UI services, time and peripherals are simulated. The callbacks run separately without real scheduling. The report records requested modes, selected execution addresses, flag writes and final control bytes. It cannot establish physical UART delivery, decoder completion, video output or FPGA reception. The standard unit tests compare the saved replay with both sets of startup log records without requiring Unicorn or firmware.

## Reproduce the output and clock trace

[Findings](../README.md#recorder-output-and-fpga-input-clock) · [Results](../evidence/output-trace.json)

From this directory, run `python3 -m unittest -v test_route` to recompute the seven USB comparisons, check the saved register and clock results, and test timestamp, window and harmonic edge cases. This requires no firmware or hardware.

For full offline replay use the two recorder images from the UART trace, both pinned FPGA unpacks from the bit 1 trace with matching same-stem `.cst` files, and the two archived SD probe logs. The script checks the input images, Verilog and logs by SHA-256. These private inputs are excluded from the repository.

```sh
uv run --no-project --with apycula==0.36 --with unicorn==2.1.4 python trace_output.py \
    stock/8339.img observer/8339.img pinned-stock.v pinned-multilane-candidate.v \
    panel-init/sd-PB.BIN mvop-enable/sd-PB.BIN > output.json
diff -u ../evidence/output-trace.json output.json
```

The ARM replay begins at `0x200877B0` with zero-filled peripheral memory. GPIO services, delays, logging and display command transfers are intercepted. Returning either 0 or 1 from the command stubs produced the same setup trace. Cold and repeat calls produced 105 and 45 peripheral writes respectively. Each saved cold write gives instruction address, destination address, byte width and value. The separate historical records are little-endian tag/value pairs from physical runs. The emulation does not model peripheral responses or run a decoder.

The FPGA trace expands macros on both sides of assignments and resolves RAM aliases with the GW2A-18C device database. It checks the UBGA324 constraints, LUT truth tables, common input clock and six modeled bus writes per image. It cannot identify the chip driving a physical net.

The USB comparison uses host reply timestamps in the interval [4, 45) seconds. For rate f the phase score is the magnitude of the mean of exp(2πift) at the sample times t. The report includes both D3 high samples and all D3 reads. Short gaps are consecutive high samples less than one second apart, counted as matches within 300 µs of an integer number of periods. The 90 Hz comparison was chosen after exploring the data. These descriptive checks are sensitive to missed pulses, jitter and harmonics. They cannot measure the pixel clock.

## Capture the timing probe

Only with FPGA version `0x2D`, or reduced `0x2E` ([timing probe](../timing_probe/README.md)), installed. The capture refuses any other version.

```sh
python3 capture_usb_video_lanes.py --timing-probe --duration 60 > timing.json
```

Each round adds two back-to-back reads of `0xE0`–`0xEF`. Both fall within one frozen snapshot, so `coherent_snapshots` must be true. `timing_probe.summary` counts the decoded values. `windows_per_host_second` gives the reference clock (× 4,095) and, with the median `l5_per_window`, an L5 frequency estimate. `l5_hz_from_frames` gives a second estimate, frames per host second times the median `d3_period`; it is the only one with `0x2E`. Everything is read-only, as for the lane capture.

