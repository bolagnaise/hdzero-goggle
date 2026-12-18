// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "clock_drift.h"

#include <math.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdlib.h>
#include <sys/time.h>

#include <log/log.h>
#include <minIni.h>

#include "core/dvr.h"
#include "driver/rtc.h"

#ifdef EMULATOR_BUILD
#define CD_INI "clock_drift.ini"
#else
#define CD_INI "/mnt/app/clock_drift.ini"
#endif

#define CD_MIN_SPAN_S     (6 * 3600) // need this long between trusted sets to measure
#define CD_MAX_PPM        150.0      // beyond this the gap was a manual set or power loss
#define CD_TICK_S         60
#define CD_PPM_SCALE      1000       // stored as milli-ppm

// Called from the main loop, the Wi-Fi time sync thread and the ELRS thread.
static pthread_mutex_t cd_mutex = PTHREAD_MUTEX_INITIALIZER;
static bool cd_loaded;
static double cd_ppm;        // + = goggle clock runs fast
static time_t cd_last_sync;  // local wall time of the last trusted set (0 = none)
static time_t cd_last_fix;   // local wall time the correction was last brought up to date
static double cd_pending_s;  // correction owed but not yet applied (< 1 s)

static time_t cd_now_local(void) {
    struct rtc_date rd;
    struct timeval tv;
    rtc_get_clock(&rd);
    rtc_rd2tv(&rd, &tv);
    return tv.tv_sec;
}

static void cd_load(void) {
    if (cd_loaded)
        return;
    cd_loaded = true;
    cd_ppm = ini_getl("drift", "ppm_milli", 0, CD_INI) / (double)CD_PPM_SCALE;
    cd_last_sync = ini_getl("drift", "last_sync", 0, CD_INI);
    if (fabs(cd_ppm) > CD_MAX_PPM)
        cd_ppm = 0;
}

static void cd_save(void) {
    ini_putl("drift", "ppm_milli", lround(cd_ppm * CD_PPM_SCALE), CD_INI);
    ini_putl("drift", "last_sync", (long)cd_last_sync, CD_INI);
}

void clock_drift_on_trusted_set(time_t new_local, const char *source) {
    pthread_mutex_lock(&cd_mutex);
    cd_load();
    time_t old_local = cd_now_local();
    bool battery = rtc_has_battery() == 0;

    if (battery && cd_last_sync > 0) {
        double span = difftime(new_local, cd_last_sync);
        double error = difftime(old_local, new_local); // + = clock was ahead
        if (span >= CD_MIN_SPAN_S) {
            // The correction already ran during the span, so this error is
            // what is left over: add it to the rate.
            double residual_ppm = error / span * 1e6;
            if (fabs(residual_ppm) <= CD_MAX_PPM) {
                double ppm = cd_ppm + residual_ppm;
                if (fabs(ppm) > CD_MAX_PPM)
                    ppm = ppm > 0 ? CD_MAX_PPM : -CD_MAX_PPM;
                LOGI("clock_drift: %s set, clock was %+.0f s off after %.1f h; drift %+.1f -> %+.1f ppm",
                     source, error, span / 3600, cd_ppm, ppm);
                cd_ppm = ppm;
            } else {
                LOGI("clock_drift: %s set, %+.0f s off after %.1f h is not drift (manual set or power loss)",
                     source, error, span / 3600);
            }
        } else {
            LOGI("clock_drift: %s set, clock was %+.0f s off (%.1f h since last set, too short to measure)",
                 source, error, span / 3600);
            if (span < 0)
                cd_last_sync = 0;
        }
    }
    // Keep the first trusted set of a measuring span as its start.
    if (cd_last_sync == 0 || difftime(new_local, cd_last_sync) >= CD_MIN_SPAN_S || !battery)
        cd_last_sync = new_local;
    cd_last_fix = new_local;
    cd_pending_s = 0;
    cd_save();
    pthread_mutex_unlock(&cd_mutex);
}

static void clock_drift_correct(void);

void clock_drift_tick(void) {
    static struct timespec last_tick;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    if (last_tick.tv_sec && now.tv_sec - last_tick.tv_sec < CD_TICK_S)
        return;
    last_tick = now;

    pthread_mutex_lock(&cd_mutex);
    clock_drift_correct();
    pthread_mutex_unlock(&cd_mutex);
}

// With cd_mutex held.
static void clock_drift_correct(void) {
    cd_load();
    if (cd_ppm == 0 || rtc_has_battery() != 0 || dvr_is_recording)
        return;

    time_t local = cd_now_local();
    if (cd_last_fix == 0 || difftime(local, cd_last_fix) < 0 || difftime(local, cd_last_fix) > 7 * 86400) {
        // First tick this boot (or the clock jumped): start counting from now.
        // Time spent powered off is corrected at the next trusted set.
        cd_last_fix = local;
        return;
    }
    cd_pending_s += difftime(local, cd_last_fix) * cd_ppm / 1e6;
    cd_last_fix = local;
    if (fabs(cd_pending_s) < 1.0)
        return;

    long step = (long)cd_pending_s; // whole seconds, toward zero
    cd_pending_s -= step;
    struct timeval tv = {.tv_sec = local - step};
    struct rtc_date rd;
    rtc_tv2rd(&tv, &rd);
    rtc_set_clock(&rd);
    cd_last_fix = tv.tv_sec;
    LOGI("clock_drift: corrected clock by %+ld s (%+.1f ppm)", -step, cd_ppm);
}
