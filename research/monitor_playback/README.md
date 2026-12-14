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

The USB settings slave at `0x65` returns three traced controls in register `0x8D`. The receiver uses a separate bus to set them at `0x64:0x8D`. The [capture tool](route/capture_usb_video_lanes.py) adds one read per round with `--include-route-state` and retains the entire byte. The original two-control comparison uses mask `0x11`. The [bit 1 trace](#register-0x8d-bit-1) extends the verified mask to `0x13`.

| USB bit | FPGA latch | Clear | Set |
| --- | --- | --- | --- |
| 0 | `R14C49_Q2` | External video pads | Internal path |
| 1 | `R20C46_Q1` | Allow qualified data selection | Force one 16-bit path |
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

All 20,154 selector samples indicated external input. Both fresh boots returned `0x10`, then `0x02`, then `0x00`. The LCD gate opened on the first transition. Bit 1 cleared about 1.81 seconds later in both runs. Times are relative to capture start, which depends on USB connection and FPGA readiness. The different timestamps alone cannot show that the SD card changed boot speed.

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

The first 61 route samples had the gate closed. All 6,661 remaining samples had it open. Bit 1 remained set after the gate opened, unlike the live RF boot. The live source also differed between tests, so this bit cannot be attributed to playback alone. The longest gap between route reads was 11.21 ms. Brief changes between reads could have gone undetected.

The SD logs appended two successful filename lookups and two blocks of 64 valid samples. In the second block, 10 samples matched the timing clip at positions where the unmodified recording differed. Those matches covered both early repetitions of the opening. The first disagreement with the expected frame ordinal occurred at claim 89 in each block. The continuous match through claim 81 was too short for the four-run timing check. None of the 18 inputs matched the full eight-run pattern. The recorder and USB traces have no common frame timestamp.

The evidence points away from sustained LCD masking. It leaves the physical recorder return path unresolved. The two original recordings and the movie index were restored and hash-verified. The USB session identifier was replaced with a label.

[Timing USB capture](evidence/timing-20261214/playback.json) · [Route and lane summary](evidence/timing-20261214/route-summary.json) · [Recorder checks](evidence/timing-20261214/recorder-checks.json) · [Live RF comparison](evidence/route-20261214/boot-comparison.json)

## Register 0x8D bit 1

**Bit 1 forces a 16-bit data choice inside the FPGA. It cannot directly hide activity on the 18 sampled inputs.** An override could explain a blank picture downstream even with the LCD gate open. The quiet input samples during playback still need an explanation. The physical recorder return could use a different path.

### Receiver decision

The bench receiver routine at `0x61D2` saves its argument in XRAM `0x0779`. It restores the saved value in R7 before testing it at `0x6278`. Nonzero selects an immediate write of `0x02` to `0x64:0x8D` at `0x627B`. Zero selects `0x00` at `0x62A1`. The routine follows the write with `0x06 = 0xFF` and saves the applied argument at `0x0764`. Startup separately writes `0x10` at `0x5E0A`. The corresponding public receiver routine starts at `0x6638`.

The four source transitions at `0x62F7`, `0x6312`, `0x632E` and `0x634A` all call this routine with 1 before selecting states 0, 2, 1 and 3 respectively. In states 2 and 3, two paths through `0x6535` and `0x6559` check helper `0x6366`. After a table check, it looks for `0x1E` from either of two status reads. Success leads to `0x63AE` or `0x63CA`, which request zero if the saved flag was set. States 0 and 1 use separate checks. This fits a source transition override. The bit alone cannot identify RF lock, an SD card or a playback request.

There is a separate lead upstream. Before the FPGA write, the same routine calls `0x8D1C` with the opposite flag. The serial sender at `0x8C61` frames the three bytes with a `0x3C` prefix and XOR checksum. The resulting frames are `3C 02 02 00 00` when asserting the override and `3C 02 02 01 01` when releasing it. The [recorder UART trace](#receiver-to-recorder-serial-command) follows both frames through the recorder and checks its reply. Changing the receiver routine would affect more than the FPGA bit.

### FPGA trace

The payload travels from `R16C47_Q1` through `R20C46_F1` to `R20C46_Q1` on commit `R20C51_F0`. Of the 19 LUTs sensitive to this latch, two lead into readback, 16 choose data and one drives their shared select. Both stock and diagnostic netlists gave the same result.

- The shared select `R39C39_F6` is high only when `R39C39_LB61` and register `0x20` bit 0 are high and `0x8D` bit 1 is clear. The source of that LB61 signal remains unresolved.
- Setting bit 1 drives this select low. All 16 switches take I0, and every I0 LUT passes its own forced data register regardless of the other inputs. These registers can change. The trace does not establish a fixed grey value.
- Clearing bit 1 allows I1 when the shared select is high. Otherwise I0 passes alternate data when its local qualifier is high, or the same forced data when low. Clearing the bit alone cannot guarantee video.

The [Gowin simulation model](https://github.com/YosysHQ/yosys/blob/main/techlibs/gowin/cells_sim.v#L107-L136) defines the switch polarity. The trace stops at the switch outputs and their DI connections. Apicula 0.36 renders the adjacent flip-flop D inputs as SEL instead of the routed DI wires. For example, `R34C38_OF0` routes to `R34C38_DI0` while the emitted flip-flop uses `R34C38_SEL0`. This ambiguity prevents a claim about the exact panel pixels. No hardware override was forced.

### Playback versus live RF

| Boot | First set | First E4 / H4 / C2 high | First clear after set | High fractions on 14 RF data pins at 30–45 s |
| --- | ---: | --- | ---: | ---: |
| Live, SD in | 0.151 s | 1.865 / 1.867 / 1.868 s | 1.961 s | 18.50–28.23% |
| Live, SD out | 0.496 s | 2.210 / 2.211 / 2.218 s | 2.306 s | 19.06–26.77% |
| Timing clip, no RF | 0.436 s | 2.146 / 2.147 / 2.156 s | Still set at 45.002 s | 0.04–0.36% |

The three early highs occurred between reads showing the override set in every boot. These pins also change without playback. They provide evidence that the sampler is working, without identifying video content. The two live boots cleared bit 1 about 1.81 seconds after it was set. The timing clip had 6,661 consecutive reads with bit 1 set. The RF source differed, so these boots cannot isolate the effect of the override on the LCD.

[Offline replay and trace](route/trace_bit1.py) · [Per-switch truth tables, firmware offsets and capture measurements](evidence/bit1-trace.json)

Each FPGA model passed 78 receiver-write and USB-read pairs, including changes to the other controls, a different register and a wrong slave address. On the installed diagnostic model all 18 raw registers passed both low and high levels at both `0x00` and `0x02` (72 reads). The test uses inferred bus connections, stable modeled pin levels and a common sample clock. A controlled comparison would hold the source and receiver messages fixed while varying only the downstream override. To establish whether recorded pixels arrive, the physical recorder output still needs to be identified independently.

## Receiver to recorder serial command

**The DM5680T sends a recording request to UART 3 on the SigmaStar SSC8339D. Neither command directly enabled video output to the FPGA in the traced code.** The diagnostic can indirectly start playback when the receiver requests recording from idle. A separate SD-ready path requested playback with either flag.

| Action at `0x61D2` | UART frame | Recorder request | Following FPGA write |
| --- | --- | --- | --- |
| Assert override | `3C 02 02 00 00` | Stop if recording | `0x64:0x8D ← 0x02` |
| Release override | `3C 02 02 01 01` | Start if stopped and allowed | `0x64:0x8D ← 0x00` |

The receiver calls `0x8D1C` to construct the command and `0x8C61` to frame it. The recorder configures UART 3 at `0x2007F8D0`. Callback `0x2007F8C8` queues bytes for parser `0x2007F954`. After the XOR check, `0x2007FAD8` stores the payload at `0x20434DED`. Both commands produce the same reply, `3E 01 02 03`, through `0x2007FC94 → 0x2007F940`. It acknowledges receipt only. The receiver reply handler at `0x8D78` has no type-2 action.

**Reading the FPGA register cannot establish the last command.** At `0x8EC5` the receiver also compares type-4 storage status at `0x089F` with the previous value at `0x08FC`. On a change it sends 1 if status is 3 and source state `0x0761` is nonzero. Otherwise it sends 0 on that change. This path does not repeat the FPGA write. In replay the recorder handler at `0x2007FD7C` preserved status bit 0 and set bit 1 when a filesystem statistics field divided by 16 reached 4,800. Its units are unresolved.

### What happens after receipt

Four direct ARM literal loads of the request address appeared in both images. They lead to the parser store, a reset on a failed storage check, the recording timer and the idle timer. The scan cannot exclude computed or indirect accesses. Recording state is a separate byte at `0x20434DAD`.

| Replayed condition | Stock recorder requests | Timing-clip observer requests |
| --- | --- | --- |
| Recording timer, stopped, flag 1 | `0x60` start recording | Same |
| Recording timer, recording, flag 0 | `0x62 → 0x00` stop and return to idle | Same |
| Playback selected, recording inactive, flag 1 | `0x60` | None, guard blocks start |
| Playback selected, recording inactive, flag 0 | None | None |
| Idle timer, flag 1, eligible file | `0x62` | `0x62 → 0x00 → 0x40` |
| Idle timer, flag 0 | None | None |
| SD-ready call site, eligible file, either flag | `0x62` | `0x62 → 0x00 → 0x40` |

The recording timer at `0x2007DFB4` calls `0x2007DEA0` to compare the request with recording state. A failed storage check clears the request at `0x2007DCC4`. The observer guards the start routine at `0x2007E160` during playback mode `0x40`. A deliberately conflicting test with recording marked active during playback still took the stop path on flag 0. There is no evidence that this combination occurred on the monitor.

The idle timer at `0x2023FAD0` can enter video state 1 through `0x20077410`. The observer hooks video startup at `0x2007D560` and separately hooks the SD-ready call at `0x2007F624`. After successful startup it checks for inactive recording, selects file index zero and checks file metadata. Active recording, failed index selection or a rejected file type prevented the playback request in the respective tests.

### What this explains about the grey screen

Both SD-ready replays produced the same observer log sequence, `[70,0] [71,64] [7,1]`. The [physical timing-clip log](evidence/timing-20261214/recorder-checks.json) contains that sequence twice. The recorder requested playback and reported success, and its pixel samples matched parts of the clip. The log cannot identify which startup hook ran or establish the UART flag. The [USB capture](evidence/timing-20261214/route-summary.json) still showed little activity on the RF-responsive inputs.

The replay intercepts media dispatch and uses simulated service results. No UART wires or video clocks were measured. Forcing flag 1 could request recording and would leave the physical video path untested. The [output and clock trace](#recorder-output-and-fpga-input-clock) follows the startup configuration and FPGA capture path.

[Replay data](evidence/recorder-uart.json) · [Replay script](route/trace_recorder_uart.py) · [Method and limits](route/README.md#reproduce-the-recorder-uart-trace)

## Recorder output and FPGA input clock

**The recorder decoded parts of the timing clip. We still have no evidence of those pixels crossing the board to the FPGA.** The recorder startup code requests 720p60. The FPGA takes its video capture clock from ball L5, which the installed USB diagnostic does not sample. The two sampled control pins also show activity without a clip.

[Output trace and seven capture summaries](evidence/output-trace.json) · [Offline replay](route/trace_output.py) · [Reproduction and limitations](route/README.md#reproduce-the-output-and-clock-trace)

### What the SSC8339D programs

In both stock v1.2.0 and the timing-clip observer, the boot call at `0x2006CC9C` enters `0x200877B0`. The firmware enumerates CCIR601 and parallel RGB, then selects the HX8394 descriptor at `0x20419C58`. Its getter at `0x20242150` returns `0x2041955C`. The firmware prints “Parallel RGB interface” for that configuration's type 3 at `0x2008713C`.

The first call runs the descriptor's initialization callback at `0x20242218`. Routine `0x20242168` sets the working dimensions to 1280 × 720. Two different timing setups follow in the replay.

1. The serial display routine at `0x201DBA00` uses a 720 × 1280 profile at `0x20419CEC`. The serial block ends with 2,160 packet bytes in the low 14 bits of `0x1F34421C`, 1,280 rows at `0x1F34422C` and mode 1 at `0x1F344214`. The replay intercepts 19 display command calls.
2. The type 3 path then calls `0x201E2BAC` with **74,250,000 Hz**. It overwrites the shared timing registers at `0x1F2C4490/94` from 470 and 1,280 to 1,280 and 720. The separate serial row register still holds 1,280. A repeat call skips the command sequence and repeats the parallel clock and timing setup.

| Final replay values | Horizontal | Vertical |
| --- | ---: | ---: |
| Active | 1,280 pixels | 720 lines |
| Start offset | 260 clocks | 25 lines |
| Total blanking | 370 clocks | 30 lines |
| Sync width | 40 clocks (0.539 µs) | 5 lines (111.1 µs) |
| Total | 1,650 clocks | 750 lines |
| Nominal rate | 45 kHz | 60 Hz |

The rate calculation divides the requested clock by 1,650 and then by 750. See [SigmaStar's timing definitions](https://wx.comake.online/doc/doc/SigmaStarDocs-SSD220-SIGMASTAR-202305231834/customer/AIOT/Ikayaki/Development/screenpara_en.html) for the convention. That related platform guide cannot establish the SSC8339D pinout. The timing helpers at `0x201E2650` and `0x201E25D0` pack the widths as `0x0528` at `0x1F2C4458`. Clock halfwords at `0x1F206720/24` end at `0x8BA0/0x002E`. The pad setup at `0x201E27D0` takes argument 20 and leaves `0x0010` at `0x1F203C50` in the zero-initialized model.

The differing profiles warrant a physical check. Neither the panel name nor these writes establish which pins drive the board, whether the clock locks, or whether playback keeps the startup settings. An earlier physical probe in playback mode `0x40` logged 1280 × 720 and the initialized flag. A separate probe in mode `0x62` logged the HX8394 pointer and type 3. The [December timing run](evidence/timing-20261214/recorder-checks.json) recorded clip samples inside the recorder without a live dump of these timing registers.

### Where the FPGA captures video

Both FPGA images have the same traced clock path. L5 (`IOB27A`, `GCLKT_5`) feeds `R55C27_IBUF_A`. LUT `R31C28_F1` XORs that input with `R14C45_Q0`. The result travels through clock spine 27 to port A of `BSRAM_42` and clocks all 16 data input registers and the two control registers. In receiver-bus replay, **register 0x8C bit 0** at address `0x64` selects clock inversion. Writing `0x8D = 0x02` leaves this latch unchanged. No physical polarity change was attempted.

| External ball | USB register | Traced use with external source selected |
| --- | --- | --- |
| L5 | None | Clock for input registers and RAM port A |
| C2 | `0xD0` | Registered at `R52C46_Q1`, drives RAM clock enable A |
| D3 | `0xD1` | Registered at `R52C47_Q0`, delayed at `R52C40_Q3` |

C2 qualifies capture. D3 is a candidate for vertical timing. No dedicated horizontal sync input was identified. Neither the FPGA netlist nor the board photos establish continuity to the SigmaStar output.

### Can the sampled controls identify playback?

The table uses seconds 4–45 of each saved run. A phase score of 1 means all D3 high samples fall at the same point in a repeating cycle. A score near zero indicates little net alignment. The last two columns count short gaps between D3 highs consistent with each rate. A gap can fit both.

| Run | C2 high | D3 high / reads | 90 Hz phase score | 90 Hz gaps | 60 Hz gaps |
| --- | ---: | ---: | ---: | ---: | ---: |
| Visible RF, SD in | 47.1% | 37 / 6,105 | 0.9998 | 23/23 | 16/23 |
| Visible RF, SD out | 46.8% | 56 / 6,134 | 0.9998 | 45/45 | 17/45 |
| Grey screen, timing clip | 55.0% | 40 / 6,130 | 0.1265 | 6/24 | 17/24 |
| Earlier timing clip | 56.6% | 28 / 6,380 | 0.0863 | 3/14 | 10/14 |
| No clip | 57.0% | 54 / 6,293 | 0.1604 | 9/43 | 26/43 |
| Transmitter off | 55.3% | 48 / 6,393 | 0.0147 | 13/36 | 23/36 |
| Earlier RF startup, picture appeared mid-run | 49.7% | 46 / 6,400 | 0.6521 | 25/28 | 11/28 |

The two visible boots show strong 90 Hz alignment on D3 highs. Their complete D3 polling schedules score below 0.003 at 90 Hz. The grey-screen run lacks that alignment, and its 60 Hz-compatible gaps also occur without playback. During seconds 30–45 the 14 RF-responsive data pins sampled high only 0.04–0.36% of the time during playback, versus 18.50–28.23% with visible RF and the card in. The USB samples cannot resolve pulse widths, establish the exact frequency or distinguish a blank raster from a different source.

**The next measurement should test timing and content together.** Count L5 edges against an independent reference, measure C2 active lengths and D3 spacing in that clock domain, and latch a signature of the 16 data bits for each frame. Compare the known clip against no-clip and visible-RF controls. A clock alone could belong to another source. If the clip signature is absent at the FPGA, a simultaneous measurement at a verified recorder output is needed to distinguish missing output from a routing problem.

## Timing and signature diagnostic (built, not flashed)

**An FPGA image for the measurement above is built and verified offline. It has not been installed.** It reports version `0x2D` and keeps every existing register. A reduced variant B (version `0x2E`) is also built and verified; it keeps the frame period, frame signature and reference window count and leaves out the L5-per-window count and the C2 timers. Sixteen new read-only registers at `0xE0`–`0xEF` give L5 edges per window of an independent clock, D3 period, last C2 high length and C2 runs per frame in L5 cycles, and a 16-bit signature of the captured data per frame. Reading the bank freezes it, so each read is one snapshot.

[Design, build and verification](timing_probe/README.md) · [Build summary and image digest](timing_probe/build-summary.json) · [Capture with `--timing-probe`](route/README.md#capture-the-timing-probe)

## Inspect the evidence

Each CSV row gives elapsed seconds from the start of that run, the pin or marker, the I²C register, and the raw byte. The per-pin summary uses samples starting four seconds into each run. Settings read as zero early in startup and later returned to their matching post-boot values in the timing and no-clip runs. [Run metadata](evidence/run-metadata.json) · [Computed pin summary](evidence/pin-summary.json)

From this directory, regenerate the summary with Python 3:

```sh
python3 summarize_capture.py evidence/*.csv
python3 summarize_capture.py --start-seconds 20 evidence/*.csv
```

The SD recording was restored and hash-verified after the playback, no-clip, and live RF experiments. The diagnostic remains installed on the bench unit.
