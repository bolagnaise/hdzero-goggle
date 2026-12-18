// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>
#include <stddef.h>

#include "lvgl/lvgl.h"

// Colour theme for the goggle menus. Picked in Settings > Theme and read at
// boot (style_init / lvgl_init run after settings_load), so a change applies
// after a restart.
typedef enum {
    UI_THEME_HDZERO = 0,
    UI_THEME_FPV_REBELS = 1,
    UI_THEME_CUSTOM = 2, // colours from [theme_custom] in setting.ini


    UI_THEME_COUNT
} ui_theme_id_t;

lv_color_t theme_bar_bg(void);       // status bar, buttons, message boxes
lv_color_t theme_panel_bg(void);     // menu and page background
lv_color_t theme_primary(void);      // selected buttons, frames and borders
lv_color_t theme_menu_border(void);  // left/right edge of the main menu
lv_color_t theme_select_bg(void);    // highlight bar behind the current row
lv_color_t theme_slider_active(void);// slider being adjusted
lv_color_t theme_title_text(void);   // page titles such as "OSD:"
lv_color_t theme_go(void);        // focused scan button (stock green)
lv_color_t theme_go_bright(void); // progress bars, highlight (stock bright green)
lv_color_t theme_go_dim(void);    // progress bars, base (stock dark green)
bool theme_is_stock(void);

// Custom theme. The colours live in [theme_custom] in setting.ini, written by
// the phone web app (POST /api/theme) or imported from theme.ini on the SD
// card. The file format is the one the web theme editor exports:
//
//   [theme]
//   name=My Theme
//   bar_bg=#000000
//   ... one key per colour above (bar_bg panel_bg primary menu_border
//   select_bg slider_active title_text go go_bright go_dim)
//
// theme_custom_save_text() checks and stores an editor file; keys it leaves
// out keep the FPV Rebels colour. Returns false (and a reason in err) if the
// text holds no valid colour.
bool theme_custom_save_text(const char *text, char *err, size_t err_size);

// Imports theme.ini from the SD card root, if there is one, then renames it
// to theme-imported.ini so it isn't imported again over a later web upload.
bool theme_custom_import_sd(void);

// Name of the custom theme ("Custom" when it has none).
void theme_custom_name(char *out, size_t size);

#ifdef __cplusplus
}
#endif
