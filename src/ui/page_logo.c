// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#include "page_logo.h"

#include <stdio.h>
#include <stdlib.h>

#include <minIni.h>

#include "../conf/ui.h"

#include "core/settings.h"
#include "lang/language.h"
#include "page_common.h"
#include "ui/ui_statusbar.h"
#include "ui/ui_style.h"
#include "ui/ui_theme.h"

enum {
    ROW_THEME = 0,
    ROW_LOGO_MODE,
    ROW_BACK,

    ROW_COUNT,
    ROW_USER_HINT = ROW_COUNT
};

static lv_coord_t col_dsc[] = {UI_OSD_COLS};
static lv_coord_t row_dsc[] = {UI_OSD_ROWS};

static btn_group_t btn_group_theme;
static btn_group_t btn_group_logo_mode;

static lv_obj_t *page_logo_create(lv_obj_t *parent, panel_arr_t *arr) {
    char buf[512];
    lv_obj_t *page = lv_menu_page_create(parent, NULL);
    lv_obj_clear_flag(page, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(page, UI_PAGE_VIEW_SIZE);
    lv_obj_add_style(page, &style_subpage, LV_PART_MAIN);

    lv_obj_t *section = lv_menu_section_create(page);
    lv_obj_add_style(section, &style_submenu, LV_PART_MAIN);
    lv_obj_set_size(section, UI_PAGE_VIEW_SIZE);

    create_text(NULL, section, false, "Theme:", LV_MENU_ITEM_BUILDER_VARIANT_2);

    lv_obj_t *cont = lv_obj_create(section);
    lv_obj_set_size(cont, UI_PAGE_VIEW_SIZE);
    lv_obj_set_pos(cont, 0, 0);
    lv_obj_set_layout(cont, LV_LAYOUT_GRID);
    lv_obj_clear_flag(cont, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_style(cont, &style_context, LV_PART_MAIN);

    // "FPV Rebels" sits in column 3 and is wider than the stock column, so
    // widen it to keep the next option's arrow clear of the text
    static bool widened = false;
    if (!widened) {
        col_dsc[3] = col_dsc[3] * 3 / 2;
        widened = true;
    }
    lv_obj_set_style_grid_column_dsc_array(cont, col_dsc, 0);
    lv_obj_set_style_grid_row_dsc_array(cont, row_dsc, 0);

    create_select_item(arr, cont);

    create_btn_group_item(&btn_group_theme, cont, 3, _lang("Colors"), "HDZero", "FPV Rebels", _lang("Custom"), "", ROW_THEME);
    create_btn_group_item(&btn_group_logo_mode, cont, 3, _lang("Logo"), "HDZero", "FPV Rebels", _lang("SD Card"), "", ROW_LOGO_MODE);
    snprintf(buf, sizeof(buf), "< %s", _lang("Back"));
    create_label_item(cont, buf, 1, ROW_BACK, 1);

    lv_obj_t *label_user_hint = lv_label_create(cont);
    snprintf(buf, sizeof(buf), "%s\n%s\n%s\n%s",
             "Colors apply after the goggles restart.",
             "Custom: make a theme in the web theme editor and send it from the phone web app,",
             "or copy its theme.ini to the SD card root and open this page to import it.",
             "SD Card logo: logo.png in the SD card root, scaled to fit the top-left logo area.");
    lv_label_set_text(label_user_hint, buf);
    lv_obj_set_style_text_font(label_user_hint, UI_PAGE_LABEL_FONT, 0);
    lv_obj_set_style_text_align(label_user_hint, LV_TEXT_ALIGN_LEFT, 0);
    lv_obj_set_style_text_color(label_user_hint, lv_color_hex(TEXT_COLOR_DEFAULT), 0);
    lv_obj_set_style_pad_top(label_user_hint, UI_PAGE_TEXT_PAD, 0);
    lv_label_set_long_mode(label_user_hint, LV_LABEL_LONG_WRAP);
    lv_obj_set_grid_cell(label_user_hint, LV_GRID_ALIGN_START, 1, 4,
                         LV_GRID_ALIGN_START, ROW_USER_HINT, 2);

    btn_group_set_sel(&btn_group_theme, g_setting.theme.id);
    btn_group_set_sel(&btn_group_logo_mode, g_setting.logo.mode);

    return page;
}

static void page_logo_enter() {
    // pick up a theme.ini or logo.png copied to the SD card since boot
    if (theme_custom_import_sd()) {
        // switch to it; the colours show after a restart
        g_setting.theme.id = UI_THEME_CUSTOM;
        ini_putl("theme", "id", g_setting.theme.id, SETTING_INI);
    }
    // the phone web app can change both while the page exists
    btn_group_set_sel(&btn_group_theme, g_setting.theme.id);
    btn_group_set_sel(&btn_group_logo_mode, g_setting.logo.mode);
    statusbar_update_logo();
}

static void on_click(uint8_t key, int sel) {
    switch (sel) {
    case ROW_THEME:
        btn_group_toggle_sel(&btn_group_theme);
        g_setting.theme.id = btn_group_get_sel(&btn_group_theme);
        ini_putl("theme", "id", g_setting.theme.id, SETTING_INI);
#ifdef EMULATOR_BUILD
        // sim.sh relaunches the emulator on this exit code, so the new
        // colours show straight away
        exit(42);
#endif
        break;

    case ROW_LOGO_MODE:
        btn_group_toggle_sel(&btn_group_logo_mode);
        g_setting.logo.mode = btn_group_get_sel(&btn_group_logo_mode);
        ini_putl("logo", "mode", g_setting.logo.mode, SETTING_INI);
        statusbar_update_logo();
        break;

    default:
        break;
    }
}

page_pack_t pp_logo = {
    .p_arr = {
        .cur = 0,
        .max = ROW_COUNT},
    .name = "Theme",
    .create = page_logo_create,
    .enter = page_logo_enter,
    .exit = NULL,
    .on_created = NULL,
    .on_update = NULL,
    .on_roller = NULL,
    .on_click = on_click,
    .on_right_button = NULL,
};
