# HDZero Monitor playback investigation history

This report records the verified milestones and limits of the HDZ3581 monitor
playback investigation on one physical monitor. [HDZero monitor repository](https://github.com/hd-zero/monitor) · [v1.2.0 release](https://github.com/hd-zero/monitor/releases/tag/v1.2.0)

## Starting point

The monitor has a DVR variant and a separate no-DVR variant. The investigation
used an MPEG-TS recording made by the DVR monitor with H.264 Main video
at 1280×720 and AAC audio. The stock v1.2.0 package contains separate
5680, FPGA and 8339 components. The 8339 component includes compiled playback
and H.264-decoder code, but the public monitor repository does not provide
monitor firmware source or a board schematic. The strings identify compiled playback code. UI reachability and the physical
video route required separate bench checks.

Static analysis found a compiled mode-0x40 playback path and browser-related
callbacks, while the stock state table does not initialize the browser state
requested by the playback-key handlers. The physical source of the relevant
front-panel event was also unknown. The startup probes exercised the compiled playback path directly.

## October 2026: playback entry and consumer evidence

The first October probe redirected a stock mode handler toward the compiled
playback path. The monitor returned to live view, and the expected front-panel
gesture did not start playback; the gesture could instead be related to
recording or source selection. A second, startup-triggered probe avoided the
unverified key route. It booted successfully but still showed live view. The stock UI route remains unverified.

Subsequent probes logged the stock setup and player calls. A recording was
accepted, the output selector was observed as LCD, and the player entered its
playback state. Early timing sampling stalled after one counter increment while
the probe deliberately held a startup callback; a probe side effect that limited the first timing result.

The decisive October consumer test removed those delays and wrapped the stock
frame getter without changing ownership, queueing or release. Each logged
startup sequence showed an initial failed request followed by a successful
stock getter result, with returned dimensions of 1280x720. Later state and
timing values were compatible with the recording duration. Recorded frames reached the monitor's native media consumer. Panel submission
remained unverified.

The physical negative control remained consistent: the operator saw live view
only. An existing-firmware HDMI check also showed no recorded playback. A
panel-initialization trace reported the stock HX8394 initialization flag as
set, while display configuration returned zero. The initialized panel flag narrowed the open questions to frame submission
and the subsequent display path.

Several route experiments then tested increasingly specific alternatives. A
FrSky-derived LCD preparation changed the native window setup only when the
stock output selector reported LCD. A following window trace confirmed that
the patch executed, but the relevant override flag was already clear. A
mode-8 route probe observed at least thirty actual HVD submissions and a
changed runtime graph through the scaler and PIP components, while sampled
queue returns were zero and terminal downstream pointers remained unresolved.
The screen still showed live input.

## 2 December 2026: visible FPGA control and recorder controls

The December review rechecked whether the recorder side was actually producing
video. A physical FPGA marker made the LCD visibly green while normal RF and
channel text remained readable. The same run logged a successful playback
request, recording off, and 61 completed PIP1 callbacks at one checkpoint and
73 at a later mount snapshot. This tied the modified FPGA circuitry to the
visible panel and confirmed recorder-side activity. The marker used no
input-pin samples and showed a constant green field.

A bus-view experiment changed colour outputs from five bits of the selected
parallel input. Offline tracing found an 18-way source selector: low selects
external package inputs and high selects internal registers. Some selected-bus
bits also reach otherwise unused LCD-output lookup-table inputs. The moving green pattern demonstrated a controllable panel path. Its source
remained unresolved.

Controls using different media were informative. A generated flat-field pulse
clip produced zero observed video callbacks, whereas the native recorder
container produced 61 completed callbacks at the comparable checkpoint. A
hybrid native recording with a controlled pulse section produced 61 and 70
callbacks at two checkpoints and preserved the recorder's transport metadata.
Software inspection confirmed that the hybrid contained the intended changing
pixel pattern, but callback counts have no presentation timestamps or pixel
identity. The native recorder container provided the reproducible playback input for
later tests.

## Remaining boundary

The unresolved fault boundary is between a functioning recorder/media
consumer and the board's selected video source or downstream panel path. The
monitor controller writes source-selection state over I2C to device `0x64`,
register `0x20`. An associated UART link exists. The playback protocol remains
unknown. The FPGA contains a selected-input latch and a separate
downstream pixel gate, yet their runtime values and physical endpoints during
playback remain unmeasured. The board's analog video hardware and FPGA package
identification do not by themselves establish a recorder return connection.

The native recording reached the media consumer and the FPGA marker reached
the panel. A recorded image on the LCD or HDMI output remains unverified.
