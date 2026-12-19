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
 *  Custom FC OSD fonts and colour.
 *
 *  The flight controller only sends character codes over MSP DisplayPort;
 *  the goggles draw every glyph from a font sheet. So the font (and its
 *  colour) is purely a goggle setting: nothing changes in Betaflight.
 *
 *  Fonts live on the SD card, one folder each:
 *      resource/OSD/FONTS/<name>/BTFL_000.bmp      720p sheet (24x36 glyphs)
 *      resource/OSD/FONTS/<name>/BTFL_FHD_000.bmp  1080p sheet (36x54), optional
 *  and the same for INAV_, ARDU_, ... sheets. A missing resolution is scaled
 *  from the other one; a missing FC variant falls back to the stock font.
 *
 *  setting.ini:
 *      [osd]
 *      font=<folder name>     (empty = built-in font)
 *      font_color=RRGGBB      (FFFFFF = colours as drawn)
 */

#define OSD_FONT_NAME_MAX 32
#define OSD_FONT_LIST_MAX 32
#define OSD_FONT_DIR      "resource/OSD/FONTS"
#define OSD_FONT_WHITE    0xFFFFFFu

// Read [osd] font / font_color from setting.ini.
void osd_font_settings_load(void);

// Current font folder name ("" = built-in) and tint colour (0xRRGGBB).
void osd_font_get(char *name, size_t size, uint32_t *color);

// Folder names are 1-31 chars of A-Z a-z 0-9 space _ - . (not starting with '.').
bool osd_font_name_valid(const char *name);

// Font sheet file names: four upper-case letters + "_000.bmp" or "_FHD_000.bmp".
bool osd_font_file_valid(const char *file);

// "<sd>/resource/OSD/FONTS/<name>" (no trailing slash).
void osd_font_dir(char *out, size_t size, const char *name);

// Font folders on the SD card that hold at least one *_000.bmp, sorted.
// Returns how many were written to names.
int osd_font_list(char names[][OSD_FONT_NAME_MAX], int max);

// Save and use a font + colour. name "" = built-in. Reloads the sheets in the
// background; the OSD redraws when they're in. Returns false for a bad name.
bool osd_font_select(const char *name, uint32_t color);

// Delete a font folder from the SD card (switches back to built-in if it was
// in use). Returns false if it doesn't exist or can't be removed.
bool osd_font_delete(const char *name);

// Apply the tint to one font pixel (0xAARRGGBB as stored by the loader).
// White/light-grey glyph fill takes the colour; black outlines, the grey
// see-through background and coloured icons stay as they are.
static inline uint32_t osd_font_tint_px(uint32_t px, uint32_t color) {
    uint32_t r = (px >> 16) & 0xff, g = (px >> 8) & 0xff, b = px & 0xff;
    uint32_t mx = r > g ? (r > b ? r : b) : (g > b ? g : b);
    uint32_t mn = r < g ? (r < b ? r : b) : (g < b ? g : b);
    if (color == OSD_FONT_WHITE || mn < 0xA0 || mx - mn > 0x30)
        return px;
    uint32_t l = (r + g + b) / 3; // shade of the fill, kept for anti-aliasing
    uint32_t cr = ((color >> 16) & 0xff) * l / 255;
    uint32_t cg = ((color >> 8) & 0xff) * l / 255;
    uint32_t cb = (color & 0xff) * l / 255;
    // never land on the see-through key colour
    if (cr == 0x7f && cg == 0x7f && cb == 0x7f)
        cb = 0x80;
    return (px & 0xff000000u) | cr << 16 | cg << 8 | cb;
}

#ifdef __cplusplus
}
#endif
