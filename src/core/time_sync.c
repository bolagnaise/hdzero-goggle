// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "time_sync.h"

#ifdef EMULATOR_BUILD
// No Wi-Fi in the simulator.
bool time_sync_done(void) { return false; }
void time_sync_start(void) {}
#else

#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include <log/log.h>
#include <minIni.h>

#include "core/clock_drift.h"
#include "core/dvr.h"
#include "core/settings.h"
#include "driver/rtc.h"
#include "ui/page_common.h"

#define TS_BUSYBOX       "/mnt/app/services/busybox/busybox"
#define TS_CURL          "/mnt/app/services/tinycurl/curl"
#define TS_GEO_URL       "http://ip-api.com/json/?fields=status,offset"
#define TS_WAIT_SECONDS  180 // give Wi-Fi up to 3 minutes to come up
#define TS_POLL_SECONDS  5
#define TS_MAX_OFFSET    (14 * 3600)

// Last detected offset lives in its own file: this thread must not rewrite
// setting.ini while the main loop may be writing it too.
#ifdef EMULATOR_BUILD
#define TS_STATE_INI "time_sync.ini"
#else
#define TS_STATE_INI "/mnt/app/time_sync.ini"
#endif

static volatile bool s_done = false;
static volatile bool s_started = false;

bool time_sync_done(void) {
    return s_done;
}

static bool ts_wanted(void) {
    return g_setting.wifi.enable && g_setting.wifi.mode == WIFI_MODE_STA &&
           ini_getl("clock", "wifi_sync", 1, SETTING_INI) != 0;
}

// wlan0 has a default route once DHCP (or the static config) is done.
static bool ts_has_route(void) {
    FILE *fp = fopen("/proc/net/route", "r");
    if (!fp)
        return false;
    char line[256];
    bool found = false;
    while (fgets(line, sizeof(line), fp)) {
        char iface[32];
        unsigned long dest;
        if (sscanf(line, "%31s %lx", iface, &dest) == 2 &&
            strcmp(iface, "wlan0") == 0 && dest == 0) {
            found = true;
            break;
        }
    }
    fclose(fp);
    return found;
}

static double ts_monotonic(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

// Query NTP without letting ntpd touch the clock (-w), so the clock moves
// only once, straight to local time. Returns UTC minus monotonic time.
static bool ts_ntp(double *utc_minus_mono) {
    FILE *fp = popen(TS_BUSYBOX " timeout 10 " TS_BUSYBOX
                     " ntpd -n -q -w -d -p pool.ntp.org -p time.google.com -p time.cloudflare.com 2>&1",
                     "r");
    if (!fp)
        return false;
    char line[256];
    bool ok = false;
    while (!ok && fgets(line, sizeof(line), fp)) {
        // "reply from 1.2.3.4: offset:+36000.123456 delay:0.031 ..."
        char *o = strstr(line, "offset:");
        if (!o)
            continue;
        char *end = NULL;
        double offset = strtod(o + 7, &end);
        if (end == o + 7)
            continue;
        struct timeval tv;
        gettimeofday(&tv, NULL);
        double now = tv.tv_sec + tv.tv_usec / 1e6;
        *utc_minus_mono = now + offset - ts_monotonic();
        ok = true;
    }
    pclose(fp); // ntpd keeps polling until timeout ends it
    return ok;
}

// "Date: Fri, 18 Dec 2026 05:49:00 GMT" -> UTC seconds.
static bool ts_parse_http_date(const char *line, time_t *out) {
    const char *p = line + 5;
    while (*p == ' ')
        p++;
    static const char *months[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    char wday[8], mon[8];
    struct tm tm;
    memset(&tm, 0, sizeof(tm));
    if (sscanf(p, "%7[^,], %d %3s %d %d:%d:%d", wday, &tm.tm_mday, mon,
               &tm.tm_year, &tm.tm_hour, &tm.tm_min, &tm.tm_sec) != 7)
        return false;
    tm.tm_mon = -1;
    for (int i = 0; i < 12; i++) {
        if (strcmp(mon, months[i]) == 0)
            tm.tm_mon = i;
    }
    if (tm.tm_mon < 0 || tm.tm_year < 2024)
        return false;
    tm.tm_year -= 1900;
    *out = timegm(&tm);
    return *out > 0;
}

// Geo-IP lookup: UTC offset in seconds for the network's location (DST
// included). Also returns the server's Date header as a fallback clock.
static bool ts_geo(long *offset, time_t *http_utc) {
    FILE *fp = popen(TS_CURL " -s -i -m 10 '" TS_GEO_URL "' 2>/dev/null", "r");
    if (!fp)
        return false;

    char line[512];
    bool ok = false;
    bool have_status = false;
    *http_utc = 0;
    while (fgets(line, sizeof(line), fp)) {
        if (strncasecmp(line, "Date:", 5) == 0) {
            ts_parse_http_date(line, http_utc);
        }
        if (strstr(line, "\"status\":\"success\"")) {
            have_status = true;
        }
        char *o = strstr(line, "\"offset\":");
        if (o) {
            char *end = NULL;
            long v = strtol(o + 9, &end, 10);
            if (end != o + 9 && v >= -TS_MAX_OFFSET && v <= TS_MAX_OFFSET) {
                *offset = v;
                ok = true;
            }
        }
    }
    pclose(fp);
    return ok && have_status;
}

static void ts_apply(double utc_minus_mono, long offset) {
    // The RTC holds whole seconds: wait for the next second boundary so the
    // clock is set within a few ms instead of up to a second off.
    double utc_now = ts_monotonic() + utc_minus_mono;
    double frac = utc_now - floor(utc_now);
    usleep((useconds_t)((1.0 - frac) * 1e6));
    time_t utc = (time_t)floor(utc_now) + 1;
    time_t local = utc + offset;
    struct tm tm;
    gmtime_r(&local, &tm);

    struct rtc_date rd = {
        .year = tm.tm_year + 1900,
        .month = tm.tm_mon + 1,
        .day = tm.tm_mday,
        .hour = tm.tm_hour,
        .min = tm.tm_min,
        .sec = tm.tm_sec,
    };
    if (rtc_has_valid_date(&rd) != 0) {
        LOGE("time_sync: computed date invalid, not applied");
        return;
    }
    clock_drift_on_trusted_set(local, "Wi-Fi");
    rtc_set_clock(&rd); // also sets the OS clock (local wall time)
    s_done = true;
    LOGI("time_sync: clock set over Wi-Fi to %04d-%02d-%02d %02d:%02d:%02d (UTC%+ld min)",
         rd.year, rd.month, rd.day, rd.hour, rd.min, rd.sec, offset / 60);
}

static void *ts_thread(void *arg) {
    (void)arg;
    pthread_detach(pthread_self());

    for (int waited = 0; waited < TS_WAIT_SECONDS; waited += TS_POLL_SECONDS) {
        if (!ts_wanted())
            return NULL;
        if (ts_has_route())
            break;
        sleep(TS_POLL_SECONDS);
    }
    if (!ts_has_route()) {
        LOGI("time_sync: Wi-Fi not connected, clock not synced");
        return NULL;
    }
    sleep(2); // let DNS settle after DHCP

    for (int attempt = 0; attempt < 3 && !s_done; attempt++) {
        long saved = ini_getl("clock", "utc_offset", 0, TS_STATE_INI);
        long offset = saved;
        time_t http_utc = 0;
        double http_mono = ts_monotonic();
        bool geo_ok = ts_geo(&offset, &http_utc);

        double utc_minus_mono = 0;
        bool ntp_ok = ts_ntp(&utc_minus_mono);
        if (!ntp_ok && http_utc > 0) {
            utc_minus_mono = (double)http_utc - http_mono;
        }

        if (ntp_ok || http_utc > 0) {
            if (geo_ok && offset != saved) {
                ini_putl("clock", "utc_offset", offset, TS_STATE_INI);
            }
            // Don't move the clock under a recording in progress; apply it
            // once recording stops (wait up to an hour).
            for (int i = 0; i < 720 && dvr_is_recording; i++)
                sleep(5);
            if (dvr_is_recording) {
                LOGI("time_sync: still recording, clock left unchanged");
                return NULL;
            }
            LOGI("time_sync: time from %s, offset %s", ntp_ok ? "NTP" : "HTTP",
                 geo_ok ? "auto" : "saved");
            ts_apply(utc_minus_mono, offset);
        } else {
            sleep(10);
        }
    }
    if (!s_done) {
        LOGI("time_sync: no time source reachable");
    }
    return NULL;
}

void time_sync_start(void) {
    if (s_started)
        return;
    s_started = true;
    pthread_t tid;
    if (pthread_create(&tid, NULL, ts_thread, NULL) != 0) {
        LOGE("time_sync: thread create failed");
    }
}
#endif // EMULATOR_BUILD
