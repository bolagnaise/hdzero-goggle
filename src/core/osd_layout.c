// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "osd_layout.h"

#include <pthread.h>
#include <stdio.h>
#include <string.h>

#include <log/log.h>
#include <minIni.h>

#include "core/osd.h"
#include "ui/page_common.h"

#define SECTION "osd_layout"

static pthread_mutex_t layout_lock = PTHREAD_MUTEX_INITIALIZER;
static osd_layout_t layout;

static bool block_ok(const osd_block_t *b) {
    return b->row >= 0 && b->col >= 0 && b->rows >= 1 && b->cols >= 1 &&
           b->row + b->rows <= HD_VMAX && b->col + b->cols <= HD_HMAX &&
           b->to_row >= 0 && b->to_col >= 0 &&
           b->to_row + b->rows <= HD_VMAX && b->to_col + b->cols <= HD_HMAX;
}

static bool layout_ok(const osd_layout_t *l, char *err, size_t err_size) {
    if (l->shift_x < -OSD_LAYOUT_SHIFT_MAX || l->shift_x > OSD_LAYOUT_SHIFT_MAX ||
        l->shift_y < -OSD_LAYOUT_SHIFT_MAX || l->shift_y > OSD_LAYOUT_SHIFT_MAX) {
        snprintf(err, err_size, "shift must be -%d..%d cells", OSD_LAYOUT_SHIFT_MAX, OSD_LAYOUT_SHIFT_MAX);
        return false;
    }
    if (l->count > OSD_LAYOUT_BLOCKS) {
        snprintf(err, err_size, "at most %d blocks", OSD_LAYOUT_BLOCKS);
        return false;
    }
    for (int i = 0; i < l->count; i++) {
        if (!block_ok(&l->block[i])) {
            snprintf(err, err_size, "block %d is off the %dx%d grid", i + 1, HD_HMAX, HD_VMAX);
            return false;
        }
    }
    return true;
}

void osd_layout_load(void) {
    osd_layout_t l = {0};
    char key[8], v[64], err[64];
    l.shift_x = (int8_t)ini_getl(SECTION, "shift_x", 0, SETTING_INI);
    l.shift_y = (int8_t)ini_getl(SECTION, "shift_y", 0, SETTING_INI);
    long n = ini_getl(SECTION, "blocks", 0, SETTING_INI);
    for (long i = 0; i < n && i < OSD_LAYOUT_BLOCKS; i++) {
        snprintf(key, sizeof(key), "b%ld", i);
        ini_gets(SECTION, key, "", v, sizeof(v), SETTING_INI);
        int r, c, h, w, tr, tc, hide;
        if (sscanf(v, "%d %d %d %d %d %d %d", &r, &c, &h, &w, &tr, &tc, &hide) != 7)
            continue;
        osd_block_t b = {(int8_t)r, (int8_t)c, (int8_t)h, (int8_t)w, (int8_t)tr, (int8_t)tc, hide != 0};
        if (block_ok(&b))
            l.block[l.count++] = b;
    }
    if (!layout_ok(&l, err, sizeof(err))) {
        LOGE("osd layout: %s, ignoring it", err);
        memset(&l, 0, sizeof(l));
    }
    pthread_mutex_lock(&layout_lock);
    layout = l;
    pthread_mutex_unlock(&layout_lock);
    LOGI("osd layout: shift %d,%d, %d blocks", l.shift_x, l.shift_y, l.count);
}

void osd_layout_get(osd_layout_t *out) {
    pthread_mutex_lock(&layout_lock);
    *out = layout;
    pthread_mutex_unlock(&layout_lock);
}

bool osd_layout_set(const osd_layout_t *in, char *err, size_t err_size) {
    if (!layout_ok(in, err, err_size))
        return false;
    char key[8], v[64];
    ini_putl(SECTION, "shift_x", in->shift_x, SETTING_INI);
    ini_putl(SECTION, "shift_y", in->shift_y, SETTING_INI);
    // drop old block keys beyond the new count
    long old = ini_getl(SECTION, "blocks", 0, SETTING_INI);
    for (long i = in->count; i < old && i < OSD_LAYOUT_BLOCKS; i++) {
        snprintf(key, sizeof(key), "b%ld", i);
        ini_puts(SECTION, key, NULL, SETTING_INI);
    }
    for (int i = 0; i < in->count; i++) {
        const osd_block_t *b = &in->block[i];
        snprintf(key, sizeof(key), "b%d", i);
        snprintf(v, sizeof(v), "%d %d %d %d %d %d %d", b->row, b->col, b->rows, b->cols, b->to_row, b->to_col,
                 b->hide ? 1 : 0);
        ini_puts(SECTION, key, v, SETTING_INI);
    }
    ini_putl(SECTION, "blocks", in->count, SETTING_INI);

    pthread_mutex_lock(&layout_lock);
    layout = *in;
    pthread_mutex_unlock(&layout_lock);
    osd_signal_update();
    return true;
}

bool osd_layout_is_identity(void) {
    pthread_mutex_lock(&layout_lock);
    bool id = layout.count == 0 && layout.shift_x == 0 && layout.shift_y == 0;
    pthread_mutex_unlock(&layout_lock);
    return id;
}

void osd_layout_apply(const uint16_t src[HD_VMAX][HD_HMAX], uint16_t dst[HD_VMAX][HD_HMAX]) {
    static uint16_t mid[HD_VMAX][HD_HMAX]; // only thread_osd calls this
    osd_layout_t l;
    osd_layout_get(&l);

    memcpy(mid, src, sizeof(mid));
    // take every block away first, so blocks can swap places
    for (int i = 0; i < l.count; i++) {
        const osd_block_t *b = &l.block[i];
        for (int r = 0; r < b->rows; r++)
            for (int c = 0; c < b->cols; c++)
                mid[b->row + r][b->col + c] = 0x20;
    }
    // then draw them where they go; a space doesn't cover what is there
    for (int i = 0; i < l.count; i++) {
        const osd_block_t *b = &l.block[i];
        if (b->hide)
            continue;
        for (int r = 0; r < b->rows; r++)
            for (int c = 0; c < b->cols; c++) {
                uint16_t ch = src[b->row + r][b->col + c];
                if (ch != 0x20)
                    mid[b->to_row + r][b->to_col + c] = ch;
            }
    }
    // shift everything; what moves off the grid is dropped
    for (int r = 0; r < HD_VMAX; r++)
        for (int c = 0; c < HD_HMAX; c++) {
            int sr = r - l.shift_y, sc = c - l.shift_x;
            dst[r][c] = (sr >= 0 && sr < HD_VMAX && sc >= 0 && sc < HD_HMAX) ? mid[sr][sc] : 0x20;
        }
}
