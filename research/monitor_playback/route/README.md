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

Each round samples 18 pads sequentially, then marker `0xFE`, then route `0x8D`. The two route bits are simultaneous. The other reads have individual timestamps relative to capture start. Compare seconds 30–45 and inspect transitions separately. The activity screen counts a live signal when at least 10 of the 14 RF-responsive pads sample high at least 10% of the time for two consecutive seconds. This is a proxy for input activity. It cannot establish frame content, RF lock or a visible picture.

For a short check without the watcher, use `python3 capture_usb_video_lanes.py --include-route-state --rounds 128`. This prints a report even if settings changed during the run, in which case the command exits with status 1.
