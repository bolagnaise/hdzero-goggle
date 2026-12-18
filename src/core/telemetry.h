// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Flight telemetry from the radio, forwarded by the goggles' ELRS backpack
 *  (our bundled build, patched by scripts/backpack/) as raw CRSF frames in
 *  MSP_ELRS_BACKPACK_CRSF_TLM. Needs "Backpack telemetry" (ESP-NOW) on the TX.
 */

#define MSP_ELRS_BACKPACK_CRSF_TLM 0x0011

// One raw CRSF frame (address, length, type, payload, crc).
void telemetry_on_crsf(const uint8_t *frame, size_t size);

// Writes a one-line summary of the telemetry fresh within the last few
// seconds ("LQ 100% -54dBm | 16.2V 12.4A 850mAh | GPS 12 -27.46812,153.02811
// 54km/h 87m"). Returns false, with an empty string, when nothing is fresh.
bool telemetry_summary(char *out, size_t size);

// Armed state from the CRSF flight mode (Betaflight and others add '*' to
// the mode name while disarmed): 1 armed, 0 disarmed, -1 unknown (no flight
// mode telemetry in the last 10 s).
int telemetry_armed(void);

#ifdef __cplusplus
}
#endif
