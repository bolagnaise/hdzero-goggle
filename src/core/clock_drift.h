// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <time.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Clock drift correction.
 *
 *  The goggle's RTC crystal runs a little fast or slow (tens of ppm, a few
 *  seconds a day). Each time the clock is set from a trusted source (Wi-Fi
 *  NTP, or the ELRS backpack's MSP_SET_RTC), the error since the previous
 *  trusted set gives the drift rate; between sets the clock is nudged by
 *  whole seconds to cancel it. Only used when the RTC keeps time across
 *  power-off (battery present). State: /mnt/app/clock_drift.ini.
 */

// Call just BEFORE the clock is set from a trusted source, with the new
// local wall time it is about to be set to.
void clock_drift_on_trusted_set(time_t new_local, const char *source);

// Call from the main loop; corrects at most once a minute, never mid-recording.
void clock_drift_tick(void);

#ifdef __cplusplus
}
#endif
