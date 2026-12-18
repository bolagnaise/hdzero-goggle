// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
//
// The Record Options the phone web app can change. Each one is stored the
// same way as the goggles' Record Option page stores it, and that page is
// refreshed afterwards so the goggle menu and the phone always agree.
#include "web_settings.h"

#include <stdio.h>
#include <string.h>

#include <minIni.h>

#include "core/dvr.h"
#include "core/settings.h"
#include "ui/page_record.h"

typedef struct {
    const char *key;
    const char *label;
    const char *const *options; // NULL: a number from min to max
    int min, max, step;
    const char *unit;
    int (*get)(void);
    void (*set)(int value);
} web_setting_t;

/* Record Mode */
static const char *const opt_record_mode[] = {"Auto", "Manual", "Screen", "Arm", NULL};
static int get_record_mode(void) {
    return g_setting.record.screen        ? 2
           : g_setting.record.mode_manual ? 1
           : g_setting.record.on_arm      ? 3
                                          : 0;
}
static void set_record_mode(int v) {
    g_setting.record.mode_manual = v == 1 || v == 2;
    g_setting.record.screen = v == 2;
    g_setting.record.on_arm = v == 3;
    settings_put_bool("record", "mode_manual", g_setting.record.mode_manual);
    settings_put_bool("record", "screen", g_setting.record.screen);
    settings_put_bool("record", "on_arm", g_setting.record.on_arm);
}

/* Record Format */
static const char *const opt_format[] = {"MP4", "TS", NULL};
static int get_format(void) { return g_setting.record.format_ts ? 1 : 0; }
static void set_format(int v) {
    g_setting.record.format_ts = v == 1;
    settings_put_bool("record", "format_ts", g_setting.record.format_ts);
}

/* Record Bitrate, in the menu's low-to-high order */
static const char *const opt_bitrate[] = {"Normal", "1/4", "1/2", "1.5x", "2x", NULL};
static const setting_record_bitrate_scale_t bitrate_values[] = {
    SETTING_RECORD_BITRATE_SCALE_NORMAL,
    SETTING_RECORD_BITRATE_SCALE_QUARTER,
    SETTING_RECORD_BITRATE_SCALE_HALF,
    SETTING_RECORD_BITRATE_SCALE_HIGH,
    SETTING_RECORD_BITRATE_SCALE_MAX,
};
static int get_bitrate(void) {
    for (int i = 0; i < (int)(sizeof(bitrate_values) / sizeof(bitrate_values[0])); i++) {
        if (bitrate_values[i] == g_setting.record.bitrate_scale)
            return i;
    }
    return 0;
}
static void set_bitrate(int v) {
    g_setting.record.bitrate_scale = bitrate_values[v];
    ini_putl("record", "bitrate_scale", g_setting.record.bitrate_scale, SETTING_INI);
}

/* Rate Control */
static const char *const opt_rc[] = {"CBR", "VBR", NULL};
static int get_rc(void) { return g_setting.record.rc_mode; }
static void set_rc(int v) {
    g_setting.record.rc_mode = v;
    ini_putl("record", "rc_mode", g_setting.record.rc_mode, SETTING_INI);
}

/* VBR Quality and Max QP */
static int get_vbr_quality(void) { return g_setting.record.vbr_quality; }
static void set_vbr_quality(int v) {
    g_setting.record.vbr_quality = v;
    ini_putl("record", "vbr_quality", v, SETTING_INI);
}
static int get_vbr_max_qp(void) { return g_setting.record.vbr_max_qp; }
static void set_vbr_max_qp(int v) {
    g_setting.record.vbr_max_qp = v;
    ini_putl("record", "vbr_max_qp", v, SETTING_INI);
}

/* Record OSD, in the menu's order */
static const char *const opt_osd[] = {"Video", "File", "Both", "Off", NULL};
static int get_osd(void) {
    if (g_setting.record.osd && g_setting.record.osd_file) return 2;
    if (g_setting.record.osd) return 0;
    if (g_setting.record.osd_file) return 1;
    return 3;
}
static void set_osd(int v) {
    g_setting.record.osd = v == 0 || v == 2;
    g_setting.record.osd_file = v == 1 || v == 2;
    settings_put_bool("record", "osd", g_setting.record.osd);
    settings_put_bool("record", "osd_file", g_setting.record.osd_file);
}

/* Naming Scheme */
static const char *const opt_naming[] = {"Digits", "Date", "ELRS", NULL};
static int get_naming(void) { return g_setting.record.naming; }
static void set_naming(int v) {
    g_setting.record.naming = v;
    ini_putl("record", "naming", v, SETTING_INI);
    if (g_setting.record.naming != SETTING_NAMING_ELRS)
        dvr_clear_race_label();
}

/* Rolling Recording */
static const char *const opt_off_on[] = {"Off", "On", NULL};
static int get_rolling(void) { return g_setting.record.rolling ? 1 : 0; }
static void set_rolling(int v) {
    g_setting.record.rolling = v == 1;
    settings_put_bool("record", "rolling", g_setting.record.rolling);
}

/* Auto DVR Stop Delay */
static int get_stop_delay(void) { return g_setting.record.stop_delay_seconds; }
static void set_stop_delay(int v) {
    g_setting.record.stop_delay_seconds = v;
    ini_putl("record", "stop_delay_seconds", v, SETTING_INI);
}

static const web_setting_t settings[] = {
    {"record_mode", "Record Mode", opt_record_mode, 0, 3, 1, NULL, get_record_mode, set_record_mode},
    {"format", "Record Format", opt_format, 0, 1, 1, NULL, get_format, set_format},
    {"bitrate", "Record Bitrate", opt_bitrate, 0, 4, 1, NULL, get_bitrate, set_bitrate},
    {"rate_control", "Rate Control", opt_rc, 0, 1, 1, NULL, get_rc, set_rc},
    {"vbr_quality", "VBR Quality", NULL, 0, VBR_QUALITY_MAX, 1, NULL, get_vbr_quality, set_vbr_quality},
    {"vbr_max_qp", "VBR Max QP", NULL, 0, VBR_MAX_QP_MAX, 1, NULL, get_vbr_max_qp, set_vbr_max_qp},
    {"record_osd", "Record OSD", opt_osd, 0, 3, 1, NULL, get_osd, set_osd},
    {"naming", "Naming Scheme", opt_naming, 0, 2, 1, NULL, get_naming, set_naming},
    {"rolling", "Rolling Recording", opt_off_on, 0, 1, 1, NULL, get_rolling, set_rolling},
    {"stop_delay", "Auto DVR Stop Delay", NULL, 0, STOP_DELAY_MAX, STOP_DELAY_STEP, "s", get_stop_delay, set_stop_delay},
};
#define SETTINGS_COUNT ((int)(sizeof(settings) / sizeof(settings[0])))

int web_settings_json(char *out, size_t size) {
    size_t len = 0;
#define EMIT(...)                                                  \
    do {                                                           \
        int n_ = snprintf(out + len, size - len, __VA_ARGS__);     \
        if (n_ < 0 || (size_t)n_ >= size - len)                    \
            return -1;                                             \
        len += (size_t)n_;                                         \
    } while (0)

    EMIT("{\"group\":\"Record Option\",\"settings\":[");
    for (int i = 0; i < SETTINGS_COUNT; i++) {
        const web_setting_t *s = &settings[i];
        EMIT("%s{\"key\":\"%s\",\"label\":\"%s\",\"value\":%d,\"min\":%d,\"max\":%d,\"step\":%d",
             i ? "," : "", s->key, s->label, s->get(), s->min, s->max, s->step);
        if (s->unit)
            EMIT(",\"unit\":\"%s\"", s->unit);
        if (s->options) {
            EMIT(",\"options\":[");
            for (int o = 0; s->options[o]; o++)
                EMIT("%s\"%s\"", o ? "," : "", s->options[o]);
            EMIT("]");
        }
        EMIT("}");
    }
    EMIT("]}");
#undef EMIT
    return (int)len;
}

bool web_settings_set(const char *key, int value) {
    for (int i = 0; i < SETTINGS_COUNT; i++) {
        const web_setting_t *s = &settings[i];
        if (strcmp(s->key, key) != 0)
            continue;
        if (value < s->min || value > s->max || (value - s->min) % s->step != 0)
            return false;
        s->set(value);
        page_record_refresh();
        return true;
    }
    return false;
}
