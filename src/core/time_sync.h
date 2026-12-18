// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Wi-Fi clock sync.
 *
 *  Once per boot, when Wi-Fi is on in client (STA) mode and the network has a
 *  route out, set the goggle clock from the internet: NTP for the time, and a
 *  geo-IP lookup for the local UTC offset (so daylight saving is handled).
 *  The goggle clock holds local wall time, like the ELRS backpack sync.
 *
 *  Controlled by [clock] wifi_sync in setting.ini (default on). The last
 *  detected offset is kept in /mnt/app/time_sync.ini and reused when the
 *  lookup fails.
 */
void time_sync_start(void);

/**
 *  True once the clock was set over Wi-Fi this boot. While true, backpack
 *  (MSP_SET_RTC) time is ignored: Wi-Fi time is preferred.
 */
bool time_sync_done(void);

#ifdef __cplusplus
}
#endif
