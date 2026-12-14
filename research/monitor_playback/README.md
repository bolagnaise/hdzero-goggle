# HDZero Monitor DVR playback investigation

Bench notes for one HDZ3581 DVR monitor. The board is marked HDZero Monitor 1R3, 2419. The investigation follows a recording through the SigmaStar recorder and tests what reaches the FPGA that drives the monitor display. See [earlier playback and display experiments](history.md).

## Board and source routing

| Part | Marking or role |
| --- | --- |
| Recorder | SigmaStar SSC8339D |
| Receiver controller | Divimath DM5680T |
| RF front end | Divimath DM6302 |
| FPGA | Gowin GW2A-LV18, UG324C8/I7 |
| External FPGA memory | ESMT M15T1G1664A, 16-bit DDR3(L) |
| Analog video | Techwell TW2865 |
| HDMI transmitter | ITE IT66121FN |

The public v1.2.0 and v1.2.1 releases have byte-identical recorder and FPGA components. Their receiver images retain the three direct writes to the selector register. [HDZero Monitor v1.2.0](https://github.com/hd-zero/monitor/releases/tag/v1.2.0) · [HDZero Monitor v1.2.1](https://github.com/hd-zero/monitor/releases/tag/v1.2.1)

Replay from the unpacked FPGA and corresponding receiver firmware identifies I²C address `0x64`, register `0x8D`. Payload bit 0 selects the 18 external inputs when clear and the FPGA's internal signals when set. Bit 4 masks the normal LCD pixel data when set. The internal branch traces partly through RAM readback and depends on the same selector outputs. The startup logo traces to three initialized FPGA memories. These connections leave the physical recorder return and the source selected during playback unresolved. [Routing evidence](evidence/routing-evidence.json)

Bit 5 in the receiver's write to register `0x20` reaches an FPGA latch that drives ball L16. The board endpoint of L16 is unresolved. Two powered USB tests got acknowledgements at the settings device `0x65` and none at `0x64`. The same USB path also saw no acknowledgements at the tested TW2865 addresses. The receiver controls above come from firmware and FPGA replay. [Routing evidence](evidence/routing-evidence.json)

The Gowin boundary-scan description maps the 18 pads to distinct SAMPLE cells. No physical JTAG capture was made. Board inspection identifies possible vias and resistor pads around the recorder and analog chip. Continuity from the SSC8339D to the FPGA or TW2865 remains unverified. [Boundary-scan mapping](evidence/routing-evidence.json)

## USB diagnostic

The diagnostic reads the raw input pads before the video selector. Address `0x65` returns one pin per register from `0xC0` through `0xD1`. A low pin returns `0x00` and a high pin returns `0x80`. The separate `0xFE` marker returns `0x80` for D2 low and `0x88` for D2 high. FPGA version register `0xFF` returns `0x2C`.

The first D2 image returned zero for both a low input and the preceding idle reply, so that run could only establish the flash contents and USB transport. A second image added the fixed marker. The 18-input image retained it. Offline replay swept all 256 register pointers with both input levels and checked 324 individual pin/address combinations. After installation, the Mac read back all 907,418 FPGA image bytes and matched the candidate digest. Three recorder flash sectors were verified against the existing observer before the FPGA install. [Pin map and verification](evidence/run-metadata.json)

The Mac reads the pins sequentially and timestamps each reply. Each run lasts 45 seconds and records over 150 samples per second per pin. This measures sampled levels and boot or source transitions. The sampling rate and per-pin timing offsets leave pixel values, pixel clocks, and bus words unresolved.

## USB source selector and LCD gate

The USB settings slave at `0x65` returns both controls in register `0x8D`. The receiver uses a separate bus to set them at `0x64:0x8D`. The [capture tool](route/capture_usb_video_lanes.py) adds one read per round with `--include-route-state` and retains the entire byte. Decode only the bits covered by mask `0x11`.

| USB bit | FPGA latch | Clear | Set |
| --- | --- | --- | --- |
| 0 | `R14C49_Q2` | External video pads | Internal path |
| 4 | `R14C43_Q4` | Pass normal LCD pixels | Mask normal LCD pixels |

[Two-bus replay](route/verify_route_replies.py) exercised 54 cases on each of the stock and 18-input FPGA models. The [108 saved cases](evidence/native-reply-verification.json) cover all four states, three bus timing ratios, two restart sequences and unrelated writes. For example, a modeled write of `0x5A` produced `0x52` on USB. The two control bits agree even when other bits differ. The models share a sampling clock and use inferred wiring aliases. These results establish the modeled mapping. Earlier live captures did not sample this register.

The existing diagnostic supports this read without another FPGA installation. The lane and marker registers still require that diagnostic. See the [readback procedure and offline checks](route/README.md).

## Recorded playback and no-clip control

Two earlier runs of the original SD recording each produced 64 sparse pixel samples at the recorder's media consumer. All 128 samples matched the decoded recording. A separate 45-second D2 capture during the original clip found three isolated highs among 4,510 replies. The recorder log and USB timestamps had no shared reference in that run.

The timing clip repeated the recording's native opening pictures in four uneven groups. The construction reused closed H.264 GOPs and preserved the original TS/PES layout and timing. Recorder evidence confirmed samples in the first four runs through observer claim 241. Later claims diverged from the expected frame ordinals.

The FPGA log carried the marker in all 7,003 rounds. E4 and H4 went high about 3.12 seconds after capture started and stayed almost continuously high. C2, which feeds RAM port CEA in the external selector branch, began toggling at the same time. The best C2 fit against the recorder-confirmed prefix appeared at 28.93 seconds. Startup-preserving block shuffles produced an equally strong or stronger fit in 33–35% of trials. No pin passed the timing comparison. [Timing capture](evidence/timing-clip.csv) · [Timing and recorder checks](evidence/run-metadata.json)

The no-clip boot used the same card in RF AUTO with its recording temporarily moved out of the playback directory. The recorder logged startup and zero filename lookups or frames. All 18 inputs returned 6,917 valid samples per pin. E4, H4 and C2 showed the same onset near 3.13 seconds. C2 was high in 57.0% of post-startup reads, compared with 56.6% during the timing-clip boot. The same short-pattern screen accepted the no-clip C2 trace. The observed C2 activity therefore occurs without recorded playback. [No-clip capture](evidence/no-clip.csv)

## Visible live video in RF AUTO

With the SD card inserted and no clip in its playback directory, the operator saw no camera image. The recorder logged startup with zero filename lookups or video frames. With the card removed and the same camera and transmitter setup, the operator confirmed the live camera image on the LCD. The 45-second USB captures contained 7,024 and 7,016 complete rounds, respectively. The RF protocol was unreported.

In the boot that showed video, 14 previously quiet data pins began sustained activity in the 18–19 second capture interval. E4 and H4, which were almost continuously high without video, began sampling low as well. C2 spent less time high. D3 remained mostly low across conditions. Turning off the transmitter with the SD card still out returned all 14 data pins to under 0.3% high in the same USB session. The transmitter-off capture contained 7,017 complete rounds. The marker was valid throughout and the final settings matched across captures.

The table gives the percentage of high reads starting 20 seconds into each respective 45-second capture. The window begins after the observed rise in activity during the visible-feed boot.

| FPGA pad | Register | Stock RAM port | Timing clip | No clip | RF, SD in, no image | RF visible, SD out | Transmitter off, same boot |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `C1` | `0xc0` | DIA0 | 0.08% | 0.16% | 0.23% | 24.21% | 0.10% |
| `D2` | `0xc1` | DIA1 | 0.21% | 0.11% | 0.15% | 23.82% | 0.15% |
| `D1` | `0xc2` | DIA2 | 0.13% | 0.16% | 0.03% | 23.34% | 0.13% |
| `E1` | `0xc3` | DIA3 | 0.08% | 0.11% | 0.05% | 28.23% | 0.10% |
| `F2` | `0xc4` | DIA4 | 0.13% | 0.13% | 0.03% | 24.92% | 0.28% |
| `F1` | `0xc5` | DIA5 | 0.26% | 0.08% | 0.00% | 27.00% | 0.08% |
| `G1` | `0xc6` | DIA6 | 0.26% | 0.11% | 0.10% | 25.95% | 0.18% |
| `E4` | `0xc7` | DIA7 | 99.72% | 99.84% | 99.69% | 82.27% | 99.72% |
| `E3` | `0xc8` | DIA9 | 0.26% | 0.08% | 0.10% | 24.64% | 0.08% |
| `F4` | `0xc9` | DIA10 | 0.05% | 0.13% | 0.08% | 24.77% | 0.21% |
| `F3` | `0xca` | DIA11 | 0.05% | 0.13% | 0.08% | 23.18% | 0.13% |
| `G3` | `0xcb` | DIA12 | 0.18% | 0.03% | 0.13% | 23.74% | 0.08% |
| `H4` | `0xcc` | DIA13 | 99.67% | 99.66% | 99.82% | 78.94% | 99.77% |
| `H3` | `0xcd` | DIA14 | 0.08% | 0.11% | 0.15% | 21.95% | 0.08% |
| `H5` | `0xce` | DIA15 | 0.10% | 0.11% | 0.05% | 21.51% | 0.08% |
| `H6` | `0xcf` | DIA16 | 0.36% | 0.21% | 0.26% | 23.61% | 0.21% |
| `C2` | `0xd0` | CEA | 56.47% | 57.26% | 54.72% | 47.78% | 55.26% |
| `D3` | `0xd1` | — | 0.49% | 0.95% | 0.62% | 0.77% | 0.67% |

The same-boot transmitter check establishes which sampled inputs respond to the live source on this unit. The timing-clip run did not show comparable data activity or a recorder-matched pattern. These measurements leave the recorder-to-FPGA route and the reason the SD-in boot showed no camera image unresolved. [SD-in capture](evidence/rf-sd-in.csv) · [Visible-feed capture](evidence/rf-visible.csv) · [Transmitter-off capture](evidence/rf-transmitter-off.csv) · [Steady-state summary](evidence/rf-steady-state.json)

## RF AUTO with selector and gate readback, 14 December 2026

The operator saw a live picture in all three 45-second captures with the same transmitter setup. The first session was already displaying video when sampling began. The operator confirmed the card was present at power-on. The next two sessions started with the monitor powered down between card changes. Each run used the [USB watcher](route/watch_route_boot.py) with the installed 18-input diagnostic. No new firmware was installed.

| Capture | Complete rounds | First observed open LCD gate | First sustained RF activity bin | High fractions across the 14 data pads, seconds 30–45 |
| --- | ---: | ---: | --- | ---: |
| [SD in, already running](evidence/route-20261214/sd-in.json) | 6,733 | Open throughout | Active at start | 14.50–29.32% |
| [SD out, fresh boot](evidence/route-20261214/sd-out.json) | 6,727 | 0.496 s | 3–4 s | 19.06–26.77% |
| [SD in, fresh boot](evidence/route-20261214/sd-in-boot.json) | 6,694 | 0.151 s | 2–3 s | 18.50–28.23% |

All 20,154 selector samples indicated external input. Both fresh boots returned `0x10`, then `0x02`, then `0x00`. The LCD gate opened on the first transition. Bit 1 cleared about 1.81 seconds later in both runs. Its function remains unknown. Times are relative to capture start, which depends on USB connection and FPGA readiness. The different timestamps alone cannot show that the SD card changed boot speed.

The route byte was `0x00` throughout the final 15 seconds of all runs. All 14 RF-responsive inputs were active in that window. The marker and lane bytes were valid throughout, FPGA version stayed at `0x2C`, and settings matched across runs. The earlier blank picture with the SD card installed did not recur. Card presence alone was insufficient to reproduce the fault. The earlier failed run lacks route samples, so the selector and LCD gate states during that failure remain unknown. Card contents and recorder activity were not independently measured in these three USB runs.

[Fresh-boot comparison](evidence/route-20261214/boot-comparison.json) · [Already-running SD-in comparison](evidence/route-20261214/comparison.json)

The published captures replace host USB session IDs with distinct labels. An initial capture with an uncertain card label was excluded. To reproduce both comparisons from this directory, run the following commands.

```sh
runs=evidence/route-20261214
python3 route/analyze_route_capture.py "$runs/sd-out.json" "$runs/sd-in-boot.json" | diff - "$runs/boot-comparison.json"
python3 route/analyze_route_capture.py "$runs/sd-out.json" "$runs/sd-in.json" | diff - "$runs/comparison.json"
```

## Timing clip with selector and LCD gate readback

On 14 December 2026 the operator saw a grey screen with the channel overlay on both attempts. The recorder delivered samples from the timing clip to its video consumer. The FPGA kept selecting its external video inputs, and the LCD gate stayed open after startup. The data pins remained quiet.

The test used RF AUTO and the same timing clip as the earlier 18-input run. The clip hash and all 820 decoded reference frames matched. The first USB capture failed on a read. The retry captured 6,722 complete rounds over 45 seconds with a valid marker, stable settings and FPGA version `0x2C`. The table compares that retry with the earlier SD-in live boot.

| Measurement | Timing clip, grey screen | Live RF, picture visible |
| --- | ---: | ---: |
| Selector bit 0 high | 0 of 6,722 | 0 of 6,694 |
| First observed open LCD gate | 0.436 s | 0.151 s |
| Raw register sequence | `0x10 → 0x02` | `0x10 → 0x02 → 0x00` |
| High fractions across 14 RF-responsive pads, seconds 30–45 | 0.04–0.36% | 18.50–28.23% |

The first 61 route samples had the gate closed. All 6,661 remaining samples had it open. Bit 1 remained set after the gate opened, unlike the live RF boot. Its function is unknown. The live source also differed between tests, so this bit cannot be attributed to playback alone. The longest gap between route reads was 11.21 ms. Brief changes between reads could have gone undetected.

The SD logs appended two successful filename lookups and two blocks of 64 valid samples. In the second block, 10 samples matched the timing clip at positions where the unmodified recording differed. Those matches covered both early repetitions of the opening. The first disagreement with the expected frame ordinal occurred at claim 89 in each block. The continuous match through claim 81 was too short for the four-run timing check. None of the 18 inputs matched the full eight-run pattern. The recorder and USB traces have no common frame timestamp.

The evidence points away from sustained LCD masking. It leaves the physical recorder return path unresolved. The two original recordings and the movie index were restored and hash-verified. The USB session identifier was replaced with a label.

[Timing USB capture](evidence/timing-20261214/playback.json) · [Route and lane summary](evidence/timing-20261214/route-summary.json) · [Recorder checks](evidence/timing-20261214/recorder-checks.json) · [Live RF comparison](evidence/route-20261214/boot-comparison.json)

## Inspect the evidence

Each CSV row gives elapsed seconds from the start of that run, the pin or marker, the I²C register, and the raw byte. The per-pin summary uses samples starting four seconds into each run. Settings read as zero early in startup and later returned to their matching post-boot values in the timing and no-clip runs. [Run metadata](evidence/run-metadata.json) · [Computed pin summary](evidence/pin-summary.json)

From this directory, regenerate the summary with Python 3:

```sh
python3 summarize_capture.py evidence/*.csv
python3 summarize_capture.py --start-seconds 20 evidence/*.csv
```

The SD recording was restored and hash-verified after the playback, no-clip, and live RF experiments. The diagnostic remains installed on the bench unit.
