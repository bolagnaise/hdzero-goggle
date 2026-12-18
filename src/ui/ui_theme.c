// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#include "ui/ui_theme.h"

#include "../conf/ui.h"
#include "core/settings.h"

typedef struct {
    uint32_t bar_bg;
    uint32_t panel_bg;
    uint32_t primary;
    uint32_t menu_border;
    uint32_t select_bg;
    uint32_t slider_active;
    uint32_t title_text;
} ui_theme_t;

static const ui_theme_t themes[UI_THEME_COUNT] = {
    [UI_THEME_HDZERO] = {
        .bar_bg = 0x131313,
        .panel_bg = 0x202020,
        .primary = 0xF44336, // lv_palette_main(LV_PALETTE_RED)
        .menu_border = 0xFF0000,
        .select_bg = UI_STYLE_SELECT_BG_COLOR,
        .slider_active = 0x00FF00,
        .title_text = TEXT_COLOR_DEFAULT,
    },
    // Colours from fpvrebels.com: logo red #db4345, site red #c33739,
    // racing orange #ff4d00, on black.
    [UI_THEME_FPV_REBELS] = {
        .bar_bg = 0x000000,
        .panel_bg = 0x0E0E0E,
        .primary = 0xDB4345,
        .menu_border = 0xDB4345,
        .select_bg = 0xC33739,
        .slider_active = 0xFF4D00,
        .title_text = 0xDB4345,
    },
};

static const ui_theme_t *cur(void) {
    int id = g_setting.theme.id;
    if (id < 0 || id >= UI_THEME_COUNT)
        id = UI_THEME_HDZERO;
    return &themes[id];
}

lv_color_t theme_bar_bg(void) { return lv_color_hex(cur()->bar_bg); }
lv_color_t theme_panel_bg(void) { return lv_color_hex(cur()->panel_bg); }
lv_color_t theme_primary(void) { return lv_color_hex(cur()->primary); }
lv_color_t theme_menu_border(void) { return lv_color_hex(cur()->menu_border); }
lv_color_t theme_select_bg(void) { return lv_color_hex(cur()->select_bg); }
lv_color_t theme_slider_active(void) { return lv_color_hex(cur()->slider_active); }
lv_color_t theme_title_text(void) { return lv_color_hex(cur()->title_text); }
bool theme_is_stock(void) { return cur() == &themes[UI_THEME_HDZERO]; }

lv_color_t theme_go(void) { return theme_is_stock() ? lv_color_make(0, 0xA0, 0) : lv_color_hex(0xDB4345); }
lv_color_t theme_go_bright(void) { return theme_is_stock() ? lv_color_make(0, 0xFF, 0) : lv_color_hex(0xFF4D00); }
lv_color_t theme_go_dim(void) { return theme_is_stock() ? lv_color_make(0, 0x80, 0) : lv_color_hex(0xA82D2F); }
