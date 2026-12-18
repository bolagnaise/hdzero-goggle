// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "telemetry.h"

#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#define CRSF_FRAMETYPE_GPS             0x02
#define CRSF_FRAMETYPE_BATTERY_SENSOR  0x08
#define CRSF_FRAMETYPE_LINK_STATISTICS 0x14
#define CRSF_FRAMETYPE_FLIGHT_MODE     0x21
#define TLM_ARM_FRESH_MS               10000
#define TLM_FRESH_MS                   3000

typedef struct {
    uint64_t link_ms, battery_ms, gps_ms;
    // link statistics
    uint8_t rssi1, rssi2, lq, antenna;
    int8_t snr;
    // battery
    uint16_t volts_dv, amps_da;
    uint32_t mah;
    uint8_t remaining;
    // gps
    int32_t lat, lon;     // degrees * 1e7
    uint16_t speed_dkmh;  // km/h * 10
    uint16_t heading_cd;  // degrees * 100
    int32_t alt_m;
    uint8_t sats;
    // flight mode
    uint64_t mode_ms;
    bool armed;
} telemetry_t;

static telemetry_t tlm;
static pthread_mutex_t tlm_mutex = PTHREAD_MUTEX_INITIALIZER;

static uint64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000u + ts.tv_nsec / 1000000u;
}

static uint16_t be16(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }
static uint32_t be24(const uint8_t *p) { return (uint32_t)p[0] << 16 | (uint32_t)p[1] << 8 | p[2]; }
static int32_t be32(const uint8_t *p) {
    return (int32_t)((uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]);
}

// Armed from the CRSF flight mode text. Betaflight and ArduPilot add '*'
// while disarmed. iNav instead sends "OK" (ready), "WAIT" or "!ERR" (arming
// blocked) while disarmed and the active mode name once armed.
static bool flight_mode_armed(const char *mode, size_t n) {
    if (mode[n - 1] == '*')
        return false;
    static const char *const inav_disarmed[] = {"OK", "WAIT", "!ERR"};
    for (size_t i = 0; i < sizeof(inav_disarmed) / sizeof(inav_disarmed[0]); i++) {
        if (n == strlen(inav_disarmed[i]) && memcmp(mode, inav_disarmed[i], n) == 0)
            return false;
    }
    return true;
}

void telemetry_on_crsf(const uint8_t *frame, size_t size) {
    // frame[1] counts type + payload + crc, so it is at least 2.
    if (size < 4 || frame[1] < 2 || frame[1] + 2u > size)
        return;
    const uint8_t type = frame[2];
    const uint8_t *p = frame + 3;
    const size_t len = frame[1] - 2; // payload, without type and crc
    uint64_t now = now_ms();

    pthread_mutex_lock(&tlm_mutex);
    switch (type) {
    case CRSF_FRAMETYPE_LINK_STATISTICS:
        if (len >= 10) {
            tlm.rssi1 = p[0];
            tlm.rssi2 = p[1];
            tlm.lq = p[2];
            tlm.snr = (int8_t)p[3];
            tlm.antenna = p[4];
            tlm.link_ms = now;
        }
        break;
    case CRSF_FRAMETYPE_BATTERY_SENSOR:
        if (len >= 8) {
            tlm.volts_dv = be16(p);
            tlm.amps_da = be16(p + 2);
            tlm.mah = be24(p + 4);
            tlm.remaining = p[7];
            tlm.battery_ms = now;
        }
        break;
    case CRSF_FRAMETYPE_GPS:
        if (len >= 15) {
            tlm.lat = be32(p);
            tlm.lon = be32(p + 4);
            tlm.speed_dkmh = be16(p + 8);
            tlm.heading_cd = be16(p + 10);
            tlm.alt_m = (int32_t)be16(p + 12) - 1000;
            tlm.sats = p[14];
            tlm.gps_ms = now;
        }
        break;
    case CRSF_FRAMETYPE_FLIGHT_MODE: {
        size_t n = strnlen((const char *)p, len);
        if (n > 0) {
            tlm.armed = flight_mode_armed((const char *)p, n);
            tlm.mode_ms = now;
        }
        break;
    }
    default:
        break;
    }
    pthread_mutex_unlock(&tlm_mutex);
}

int telemetry_armed(void) {
    uint64_t now = now_ms();
    pthread_mutex_lock(&tlm_mutex);
    int armed = (tlm.mode_ms && now - tlm.mode_ms <= TLM_ARM_FRESH_MS) ? tlm.armed : -1;
    pthread_mutex_unlock(&tlm_mutex);
    return armed;
}

static bool fresh(uint64_t at, uint64_t now) {
    return at && now - at <= TLM_FRESH_MS;
}

bool telemetry_summary(char *out, size_t size) {
    uint64_t now = now_ms();
    pthread_mutex_lock(&tlm_mutex);
    telemetry_t t = tlm;
    pthread_mutex_unlock(&tlm_mutex);

    size_t n = 0;
    out[0] = '\0';
#define APPEND(...)                                                     \
    do {                                                                \
        if (n < size) {                                                 \
            int w = snprintf(out + n, size - n, __VA_ARGS__);           \
            if (w > 0) n += (size_t)w;                                  \
        }                                                               \
    } while (0)

    if (fresh(t.link_ms, now)) {
        uint8_t rssi = (t.antenna && t.rssi2) ? t.rssi2 : t.rssi1;
        APPEND("LQ %u%% -%udBm SNR %d", t.lq, rssi, t.snr);
    }
    if (fresh(t.battery_ms, now)) {
        APPEND("%s%u.%uV %u.%uA %umAh", n ? " | " : "", t.volts_dv / 10, t.volts_dv % 10,
               t.amps_da / 10, t.amps_da % 10, (unsigned)t.mah);
    }
    if (fresh(t.gps_ms, now) && t.sats) {
        int32_t alat = t.lat < 0 ? -t.lat : t.lat, alon = t.lon < 0 ? -t.lon : t.lon;
        APPEND("%sGPS %u %s%d.%07d,%s%d.%07d %ukm/h %dm", n ? " | " : "", t.sats,
               t.lat < 0 ? "-" : "", alat / 10000000, alat % 10000000,
               t.lon < 0 ? "-" : "", alon / 10000000, alon % 10000000,
               t.speed_dkmh / 10, t.alt_m);
    }
#undef APPEND
    return out[0] != '\0';
}
