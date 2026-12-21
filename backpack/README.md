<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# ExpressLRS Backpack source (GPL-3.0)

The goggle firmware bundles an ExpressLRS Backpack build for the goggles'
built-in ESP32 (flashed by **Firmware → Update ESP32**). The Backpack is
GPL-3.0, so its complete corresponding source is published here.

- Upstream: <https://github.com/ExpressLRS/Backpack>, tag **1.5.9**
- PlatformIO target: `HDZero_Goggle_ESP32_Backpack_via_UART`
- Patches, applied in order:
  - `0001-hdzero-forward-crsf-telemetry.patch`: forwards the radio's CRSF
    telemetry to the goggles.
  - `0002-bob9-race-day-channel-broadcast-rtc-dvr-name.patch`: bob9's race-day
    changes (goggle channel broadcast, DVR names, RTC relay) from
    <https://github.com/bob9/Backpack> (GPL-3.0). Credit: bob9.

The goggles show the bundled version as `1.5.9+hdz-telemetry+bob9-raceday`.

| Firmware release | Backpack source |
|------------------|-----------------|
| v1, v1.1 | tag 1.5.9 + `0001` only (version `1.5.9+hdz-telemetry`) |
| v1.2, v1.3 and later | tag 1.5.9 + `0001` + `0002` |

Earlier race-day test builds did not bundle the Backpack.

`build_backpack.sh` is the script the firmware build uses (it expects the
patches in `scripts/backpack/` of the firmware tree; the steps below do the
same by hand). From v1.4 each release also attaches a
`expresslrs-backpack-*-hdzero-source.tar.gz` with the exact source it bundles.

## Build it

```sh
git clone --depth 1 --branch 1.5.9 https://github.com/ExpressLRS/Backpack.git
cd Backpack
git apply ../0001-hdzero-forward-crsf-telemetry.patch
git apply ../0002-bob9-race-day-channel-broadcast-rtc-dvr-name.patch
cd "$(dirname "$(find . -maxdepth 2 -name platformio.ini | head -1)")"
pio run -e HDZero_Goggle_ESP32_Backpack_via_UART
```

The build writes `firmware.bin`, `bootloader.bin` and `partitions.bin` to
`.pio/build/HDZero_Goggle_ESP32_Backpack_via_UART/`; the goggles also need
`boot_app0.bin` from the Arduino ESP32 framework package.

If a release ever bundles a different Backpack tag or patch set, this folder
is updated in the same release.
