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
} ui_theme_t;

static const ui_theme_t themes[UI_THEME_COUNT] = {
    [UI_THEME_HDZERO] = {
        .bar_bg = 0x131313,
        .panel_bg = 0x202020,
        .primary = 0xF44336, // lv_palette_main(LV_PALETTE_RED)
        .menu_border = 0xFF0000,
        .select_bg = UI_STYLE_SELECT_BG_COLOR,
        .slider_active = 0x00FF00,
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
