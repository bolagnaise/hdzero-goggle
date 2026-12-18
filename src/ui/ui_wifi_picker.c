// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "ui_wifi_picker.h"

#include <stdio.h>
#include <string.h>

#include <lvgl/lvgl.h>

#include "../conf/ui.h"
#include "core/common.hh"
#include "lang/language.h"
#include "ui/ui_style.h"

#define ROWS_VISIBLE 9
#define ROWS_MAX     (2 + WIFI_SAVED_MAX + WIFI_SCAN_MAX + 1)

typedef enum {
    ROW_RESCAN = 0,
    ROW_HIDDEN,
    ROW_SAVED,
    ROW_SCANNED,
    ROW_CLOSE,
} row_kind_t;

typedef struct {
    row_kind_t kind;
    int saved_index;              // ROW_SAVED
    wifi_scan_entry_t scan;       // ROW_SCANNED, and ROW_SAVED when in range
    bool in_range;
} row_t;

static struct {
    lv_obj_t *box;
    lv_obj_t *title;
    lv_obj_t *rows[ROWS_VISIBLE];
    lv_obj_t *help;
    lv_timer_t *timer;
    row_t items[ROWS_MAX];
    int count;
    int sel;
    int top;
    int forget_armed; // saved index waiting for a second Func click, or -1
    wifi_scan_state_t shown_state;
} picker = {0};

static void signal_text(int dbm, char *out, size_t size) {
    // Four steps, like a phone's Wi-Fi icon.
    int bars = dbm >= -55 ? 4 : dbm >= -65 ? 3 : dbm >= -75 ? 2 : 1;
    snprintf(out, size, "%.*s%.*s %d dBm", bars, "||||", 4 - bars, "....", dbm);
}

static void build_items(void) {
    wifi_scan_entry_t found[WIFI_SCAN_MAX];
    int nfound = wifi_scan_state() == WIFI_SCAN_DONE ? wifi_scan_results(found, WIFI_SCAN_MAX) : 0;
    bool used[WIFI_SCAN_MAX] = {false};

    int n = 0;
    picker.items[n++] = (row_t){.kind = ROW_RESCAN};

    // Saved networks first, with their signal when they are in range.
    for (int i = 0; i < wifi_saved_count(); i++) {
        row_t r = {.kind = ROW_SAVED, .saved_index = i};
        for (int f = 0; f < nfound; f++) {
            if (strcmp(found[f].ssid, wifi_saved_get(i)->ssid) == 0) {
                r.scan = found[f];
                r.in_range = true;
                used[f] = true;
            }
        }
        picker.items[n++] = r;
    }
    for (int f = 0; f < nfound; f++) {
        if (!used[f])
            picker.items[n++] = (row_t){.kind = ROW_SCANNED, .scan = found[f], .in_range = true};
    }
    picker.items[n++] = (row_t){.kind = ROW_HIDDEN};
    picker.items[n++] = (row_t){.kind = ROW_CLOSE};
    picker.count = n;
    if (picker.sel >= n)
        picker.sel = n - 1;
}

static void render(void) {
    char text[160], sig[24];

    switch (wifi_scan_state()) {
    case WIFI_SCAN_RUNNING:
        snprintf(text, sizeof(text), "%s  -  %s...", _lang("Join Wi-Fi"), _lang("Scanning"));
        break;
    case WIFI_SCAN_FAILED:
        snprintf(text, sizeof(text), "%s  -  %s", _lang("Join Wi-Fi"), _lang(wifi_scan_error()));
        break;
    default:
        snprintf(text, sizeof(text), "%s", _lang("Join Wi-Fi"));
        break;
    }
    lv_label_set_text(picker.title, text);

    if (picker.sel < picker.top)
        picker.top = picker.sel;
    if (picker.sel >= picker.top + ROWS_VISIBLE)
        picker.top = picker.sel - ROWS_VISIBLE + 1;

    for (int v = 0; v < ROWS_VISIBLE; v++) {
        int i = picker.top + v;
        lv_obj_t *label = picker.rows[v];
        if (i >= picker.count) {
            lv_obj_add_flag(label, LV_OBJ_FLAG_HIDDEN);
            continue;
        }
        lv_obj_clear_flag(label, LV_OBJ_FLAG_HIDDEN);
        const row_t *r = &picker.items[i];
        switch (r->kind) {
        case ROW_RESCAN:
            snprintf(text, sizeof(text), "%s", _lang("Scan again"));
            break;
        case ROW_HIDDEN:
            snprintf(text, sizeof(text), "%s...", _lang("Hidden network"));
            break;
        case ROW_CLOSE:
            snprintf(text, sizeof(text), "< %s", _lang("Back"));
            break;
        case ROW_SAVED: {
            const wifi_saved_t *s = wifi_saved_get(r->saved_index);
            if (picker.forget_armed == r->saved_index) {
                snprintf(text, sizeof(text), "%s?  %s", _lang("Forget"), s->ssid);
            } else if (r->in_range) {
                signal_text(r->scan.signal, sig, sizeof(sig));
                snprintf(text, sizeof(text), "%s    %s  %s", s->ssid, sig, _lang("Saved"));
            } else {
                snprintf(text, sizeof(text), "%s    %s", s->ssid, _lang("Saved"));
            }
            break;
        }
        case ROW_SCANNED:
            signal_text(r->scan.signal, sig, sizeof(sig));
            snprintf(text, sizeof(text), "%s    %s  %s", r->scan.ssid, sig,
                     wifi_security_name(r->scan.security));
            break;
        }
        lv_label_set_text(label, text);
        bool on = i == picker.sel;
        lv_obj_set_style_bg_opa(label, on ? LV_OPA_COVER : LV_OPA_TRANSP, 0);
    }
}

static void timer_cb(lv_timer_t *t) {
    (void)t;
    wifi_scan_state_t s = wifi_scan_state();
    if (s != picker.shown_state) {
        picker.shown_state = s;
        build_items();
        render();
    }
}

bool wifi_picker_active(void) {
    return picker.box && !lv_obj_has_flag(picker.box, LV_OBJ_FLAG_HIDDEN);
}

static void create(void) {
    lv_obj_t *box = lv_obj_create(lv_scr_act());
    lv_obj_add_style(box, &style_keyboard[KB_STYLE_MAIN], LV_PART_MAIN);
    lv_obj_set_size(box, LV_PCT(62), LV_SIZE_CONTENT);
    lv_obj_align(box, LV_ALIGN_CENTER, 0, 0);
    lv_obj_clear_flag(box, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_flex_flow(box, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(box, 4, 0);

    picker.title = lv_label_create(box);
    lv_obj_set_style_text_font(picker.title, UI_MENU_ENTRY_FONT, 0);
    lv_obj_set_style_text_color(picker.title, lv_color_hex(0xffffff), 0);
    lv_obj_set_style_pad_bottom(picker.title, 8, 0);

    for (int v = 0; v < ROWS_VISIBLE; v++) {
        lv_obj_t *l = lv_label_create(box);
        lv_obj_set_width(l, LV_PCT(100));
        lv_label_set_long_mode(l, LV_LABEL_LONG_DOT);
        lv_obj_set_style_text_font(l, UI_MENU_ENTRY_FONT, 0);
        lv_obj_set_style_text_color(l, lv_color_hex(0xffffff), 0);
        lv_obj_set_style_bg_color(l, lv_color_hex(0x4060a0), 0);
        lv_obj_set_style_pad_all(l, 4, 0);
        lv_obj_set_style_radius(l, 4, 0);
        picker.rows[v] = l;
    }

    picker.help = lv_label_create(box);
    lv_obj_set_width(picker.help, LV_PCT(100));
    lv_label_set_long_mode(picker.help, LV_LABEL_LONG_WRAP);
    lv_obj_set_style_text_font(picker.help, UI_PAGE_LABEL_FONT, 0);
    lv_obj_set_style_text_color(picker.help, lv_color_hex(0xa0a0a0), 0);
    lv_obj_set_style_pad_top(picker.help, 8, 0);
    char help[192];
    snprintf(help, sizeof(help), "%s. %s. %s.", _lang("Scroll to move, click to choose"),
             _lang("Func click on a saved network: forget it"),
             _lang("Func hold: close"));
    lv_label_set_text(picker.help, help);
    picker.box = box;
}

void wifi_picker_open(void) {
    if (!picker.box)
        create();
    lv_obj_move_foreground(picker.box);
    lv_obj_clear_flag(picker.box, LV_OBJ_FLAG_HIDDEN);
    picker.sel = 0;
    picker.top = 0;
    picker.forget_armed = -1;
    wifi_scan_start();
    picker.shown_state = wifi_scan_state();
    build_items();
    // Start on the first network rather than on "Scan again".
    if (picker.count > 3)
        picker.sel = 1;
    render();
    if (!picker.timer)
        picker.timer = lv_timer_create(timer_cb, 200, NULL);
}

void wifi_picker_close(void) {
    if (picker.timer) {
        lv_timer_del(picker.timer);
        picker.timer = NULL;
    }
    if (picker.box)
        lv_obj_add_flag(picker.box, LV_OBJ_FLAG_HIDDEN);
}

void wifi_picker_roller(uint8_t key) {
    picker.forget_armed = -1;
    if (key == DIAL_KEY_UP)
        picker.sel = picker.sel + 1 < picker.count ? picker.sel + 1 : 0;
    else
        picker.sel = picker.sel > 0 ? picker.sel - 1 : picker.count - 1;
    render();
}

bool wifi_picker_click(wifi_pick_t *pick) {
    memset(pick, 0, sizeof(*pick));
    const row_t *r = &picker.items[picker.sel];
    picker.forget_armed = -1;
    switch (r->kind) {
    case ROW_RESCAN:
        wifi_scan_start();
        picker.shown_state = WIFI_SCAN_RUNNING;
        build_items();
        render();
        return false;
    case ROW_HIDDEN:
        pick->kind = WIFI_PICK_HIDDEN;
        break;
    case ROW_CLOSE:
        pick->kind = WIFI_PICK_CANCEL;
        break;
    case ROW_SAVED: {
        const wifi_saved_t *s = wifi_saved_get(r->saved_index);
        pick->kind = WIFI_PICK_SAVED;
        snprintf(pick->ssid, sizeof(pick->ssid), "%s", s->ssid);
        snprintf(pick->passwd, sizeof(pick->passwd), "%s", s->passwd);
        pick->security = s->security;
        break;
    }
    case ROW_SCANNED:
        if (r->scan.security == WIFI_SEC_EAP) {
            lv_label_set_text(picker.title, _lang("Enterprise networks are not supported"));
            return false;
        }
        pick->kind = WIFI_PICK_NEW;
        snprintf(pick->ssid, sizeof(pick->ssid), "%s", r->scan.ssid);
        pick->security = r->scan.security;
        break;
    }
    wifi_picker_close();
    return true;
}

bool wifi_picker_right_button(bool is_short) {
    if (!is_short) {
        wifi_picker_close();
        return true;
    }
    const row_t *r = &picker.items[picker.sel];
    if (r->kind != ROW_SAVED)
        return false;
    if (picker.forget_armed == r->saved_index) {
        wifi_saved_forget(r->saved_index);
        picker.forget_armed = -1;
        build_items();
    } else {
        picker.forget_armed = r->saved_index;
    }
    render();
    return false;
}
