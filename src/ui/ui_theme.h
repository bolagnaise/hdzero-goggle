#pragma once

#ifdef __cplusplus
extern "C" {
#endif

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

#ifdef __cplusplus
}
#endif
