// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "core/msp_displayport.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Goggle-side FC OSD layout.
 *
 *  The FC sends a 50x18 grid of characters, not named elements, so the
 *  goggles move fixed boxes of cells. Laid out at draw time only: the
 *  per-clip .osd file keeps what the FC sent.
 *
 *  1. Each block takes the cells of its box (row, col, rows x cols) away
 *     from where the FC put them and draws them at (to_row, to_col), or
 *     nowhere if hidden.
 *  2. The whole result is shifted by (shift_x, shift_y) cells.
 *
 *  setting.ini:
 *      [osd_layout]
 *      shift_x=0
 *      shift_y=0
 *      blocks=<n>
 *      b0=row col rows cols to_row to_col hide
 */

#define OSD_LAYOUT_BLOCKS 16
#define OSD_LAYOUT_SHIFT_MAX 10

typedef struct {
    int8_t row, col, rows, cols; // box on the FC grid
    int8_t to_row, to_col;       // where it is drawn (before the shift)
    bool hide;
} osd_block_t;

typedef struct {
    int8_t shift_x, shift_y;
    uint8_t count;
    osd_block_t block[OSD_LAYOUT_BLOCKS];
} osd_layout_t;

// Read [osd_layout] from setting.ini.
void osd_layout_load(void);

// Current layout (a copy).
void osd_layout_get(osd_layout_t *out);

// Check, save and use a layout. Returns false (and why in err) if a value
// is out of range; nothing changes then.
bool osd_layout_set(const osd_layout_t *in, char *err, size_t err_size);

// True when the layout moves nothing.
bool osd_layout_is_identity(void);

// dst = src laid out. dst and src must not overlap.
void osd_layout_apply(const uint16_t src[HD_VMAX][HD_HMAX], uint16_t dst[HD_VMAX][HD_HMAX]);

#ifdef __cplusplus
}
#endif
