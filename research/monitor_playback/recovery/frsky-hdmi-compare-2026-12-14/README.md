# FrSky and HDZero playback display paths, 14 December 2026

This is an offline comparison after HDMI runs 1–4
([hdmi-frame](../hdmi-frame-2026-12-14/README.md)), in which the TV did not change.

## FrSky's LCD recipe is already installed

FrSky's browser sets configuration key `0x5D` to 1 for output selector 1 (LCD). Its
playback setup then calls the native display configuration with custom mode 8. The
observer base used for every HDMI run already includes this. The `0x20021B48` call to
the `0x5D` query is redirected to `0x2007E188`, which returns 1 when the output getter
`0x2001E7A8` reports 1. The observer also adds the native panel query and window reset.
HDMI runs 1–4 therefore all ran with FrSky's display preparation, so that recipe does
not make playback appear on HDMI.

## Stock playback setup by output device

In `0x20021B48`–`0x20021C88`:

| Key `0x5D` | Output byte `0x203390E7` | Display configuration `0x20056D2C` |
| --- | --- | --- |
| 1 | any | mode 8 |
| 0 | 3 | mode 4 |
| 0 | 4 | mode 5 |
| 0 | 5 | mode 6 |
| 0 | 1 (initial) or 2 | not called |

## The SDK HDMI output device is never selected

`AHC_SetDisplayOutputDev` at `0x2001E6C8` returns an error unless the media mode is idle.
It maps devices to output bytes and initialisers:

| Device | Output byte | Initialiser |
| --- | --- | --- |
| 0 | 3 | `0x2001E1EC` |
| 1 | 4 | `0x2001E258` |
| 2 | 5 | `0x2001E4BC` |
| 3 | 1 (LCD) | `0x2001E2C4` |
| 4 | 6 | `0x2001E1AC` |

Initialiser `0x2001E4BC` is the HDMI path. It calls `0x20056184(5)` and an output
configuration at `0x20049FEC`, sets 44,100 Hz audio at `0x2004A190`, then calls display
configuration mode 6 at 1280×720. The resources include the strings `HDMI Output`,
`HDMI/TV only for playback.` and `HDMIOutputFormat`.

HDZero's only call to the device switch is `0x2001EA24`, which selects device 3 (LCD)
when the output byte is not 1 or 2. FrSky's only call is `0x200E4784`, the same LCD
fallback. Neither firmware ever selects the SDK HDMI device, so FrSky gives no playback
recipe for it.

## Candidate next measurements

1. Before the playback request, while the mode is idle, call
   `AHC_SetDisplayOutputDev(2, 0)`. Playback setup then takes display mode 6. This tests
   whether the recorder's native HDMI output path, rather than its LCD timing, feeds the
   board's IT66121. A power cycle restores output byte 1.
2. FPGA register `0x8D` bit 0 switches the FPGA between its external inputs and its
   internal signals ([selector-register](../selector-register-2026-12-09/README.md)).
   That path explains how a recorder picture could reach the FPGA-driven LCD. It is
   written by the receiver MCU over I²C, not by the recorder.
