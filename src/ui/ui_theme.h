// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

#include <stdbool.h>

#include "lvgl/lvgl.h"

// Colour theme for the goggle menus. Picked in Settings > Theme and read at
// boot (style_init / lvgl_init run after settings_load), so a change applies
// after a restart.
typedef enum {
    UI_THEME_HDZERO = 0,
    UI_THEME_FPV_REBELS = 1,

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

#ifdef __cplusplus
}
#endif
