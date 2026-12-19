#include "page_osd.h"

#include <stdio.h>
#include <string.h>

#include <log/log.h>
#include <minIni.h>

#include "../conf/ui.h"

#include "core/app_state.h"
#include "core/common.hh"
#include "core/dvr.h"
#include "core/msp_displayport.h"
#include "core/osd.h"
#include "core/osd_font.h"
#include "driver/hardware.h"
#include "lang/language.h"
#include "page_common.h"
#include "ui/ui_main_menu.h"
#include "ui/ui_osd_element_pos.h"
#include "ui/ui_porting.h"
#include "ui/ui_style.h"
#include "util/math.h"

// Layout: what is shown first (show now, at startup), then where (layout,
// orbit, HDMI In), then the element editor and a live look at the source.
enum {
    ROW_OSD_VISIBLE = 0,
    ROW_OSD_STARTUP_VISIBILITY,
    ROW_OSD_MODE,
    ROW_OSD_ORBIT,
    ROW_OSD_HDMI,
    ROW_OSD_FONT,
    ROW_OSD_FONT_COLOR,
    ROW_ADJUST_OSD_ELEMENTS,
    ROW_VIEW_SOURCE,
    ROW_BACK,

    ROW_COUNT,
    ROW_USER_HINT = ROW_COUNT
};

static lv_coord_t col_dsc[] = {UI_OSD_COLS};
static lv_coord_t row_dsc[] = {UI_OSD_ROWS};

static btn_group_t btn_group_osd_orbit;
static btn_group_t btn_group_osd_mode;
static btn_group_t btn_group_osd_startup_visibility;
static btn_group_t btn_group_osd_hdmi;
static btn_group_t btn_group_osd_visible;
static lv_obj_t *label_view_source;
static lv_obj_t *label_font;
static lv_obj_t *label_font_color;

// Custom FC OSD font (folders in resource/OSD/FONTS on the SD card) and
// colour. Clicking a row steps to the next choice.
static char font_names[OSD_FONT_LIST_MAX][OSD_FONT_NAME_MAX];
static int font_count;

static const struct {
    const char *name;
    uint32_t rgb;
} font_colors[] = {
    {"White", 0xFFFFFF},
    {"Yellow", 0xFFE14D},
    {"Orange", 0xFF9A2E},
    {"Red", 0xFF4D4D},
    {"Pink", 0xFF7AD9},
    {"Purple", 0xB98CFF},
    {"Blue", 0x5AA9FF},
    {"Cyan", 0x4DF2FF},
    {"Green", 0x5CFF6E},
};
#define FONT_COLOR_COUNT (int)(sizeof(font_colors) / sizeof(font_colors[0]))

static void update_font_labels(void) {
    char name[OSD_FONT_NAME_MAX], buf[96];
    uint32_t color;
    osd_font_get(name, sizeof(name), &color);
    if (name[0])
        snprintf(buf, sizeof(buf), "%s", name);
    else if (font_count)
        snprintf(buf, sizeof(buf), "%s (%d %s)", _lang("Built-in"), font_count, "on SD");
    else
        snprintf(buf, sizeof(buf), "%s", _lang("Built-in"));
    lv_label_set_text(label_font, buf);

    const char *cname = "Custom";
    for (int i = 0; i < FONT_COLOR_COUNT; i++)
        if (font_colors[i].rgb == color)
            cname = font_colors[i].name;
    snprintf(buf, sizeof(buf), "#%06X %s#", (unsigned)color, _lang(cname));
    lv_label_set_text(label_font_color, buf);
}

static void next_font(void) {
    char name[OSD_FONT_NAME_MAX];
    uint32_t color;
    osd_font_get(name, sizeof(name), &color);
    font_count = osd_font_list(font_names, OSD_FONT_LIST_MAX);
    // Built-in -> first SD font -> ... -> last -> Built-in
    int cur = -1;
    for (int i = 0; i < font_count; i++)
        if (strcmp(font_names[i], name) == 0)
            cur = i;
    int next = cur + 1;
    osd_font_select(next < font_count ? font_names[next] : "", color);
}

static void next_font_color(void) {
    char name[OSD_FONT_NAME_MAX];
    uint32_t color;
    osd_font_get(name, sizeof(name), &color);
    int cur = -1;
    for (int i = 0; i < FONT_COLOR_COUNT; i++)
        if (font_colors[i].rgb == color)
            cur = i;
    // a custom colour from the phone app steps to White
    osd_font_select(name, font_colors[(cur + 1) % FONT_COLOR_COUNT].rgb);
}

// "View Source: HDZero 720p60 (BTFL)" -- what the OSD is drawn over.
static void update_view_source_label(void) {
    char buf[96];
    const char *name = "HDZero";
    char detail[48] = "";
    switch (g_source_info.source) {
    case SOURCE_HDZERO: {
        static const char *const modes[] = {"720p50", "720p60", "720p30", "540p90", "540p60",
                                            "960x720p60", "540p90 crop", "1080p30", "1080p24"};
        video_resolution_t mode = CAM_MODE;
        snprintf(detail, sizeof(detail), "%s, FC %.4s",
                 (unsigned)mode < sizeof(modes) / sizeof(modes[0]) ? modes[mode] : "?", fc_variant);
        break;
    }
    case SOURCE_HDMI_IN:
        name = "HDMI In";
        snprintf(detail, sizeof(detail), "%s", g_source_info.hdmi_in_status ? _lang("signal") : _lang("no signal"));
        break;
    case SOURCE_AV_IN:
        name = "AV In";
        break;
    case SOURCE_AV_MODULE:
    default:
        name = _lang("Analog");
        break;
    }
    if (detail[0])
        snprintf(buf, sizeof(buf), "%s: %s (%s)", _lang("View Source"), name, detail);
    else
        snprintf(buf, sizeof(buf), "%s: %s", _lang("View Source"), name);
    lv_label_set_text(label_view_source, buf);
}

static lv_obj_t *page_osd_create(lv_obj_t *parent, panel_arr_t *arr) {
    char buf[640];
    lv_obj_t *page = lv_menu_page_create(parent, NULL);
    lv_obj_clear_flag(page, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(page, UI_PAGE_VIEW_SIZE);
    lv_obj_add_style(page, &style_subpage, LV_PART_MAIN);

    lv_obj_t *section = lv_menu_section_create(page);
    lv_obj_add_style(section, &style_submenu, LV_PART_MAIN);
    lv_obj_set_size(section, UI_PAGE_VIEW_SIZE);

    create_text(NULL, section, false, "OSD:", LV_MENU_ITEM_BUILDER_VARIANT_2);

    lv_obj_t *cont = lv_obj_create(section);
    lv_obj_set_size(cont, UI_PAGE_VIEW_SIZE);
    lv_obj_set_pos(cont, 0, 0);
    lv_obj_set_layout(cont, LV_LAYOUT_GRID);
    lv_obj_clear_flag(cont, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_style(cont, &style_context, LV_PART_MAIN);

    lv_obj_set_style_grid_column_dsc_array(cont, col_dsc, 0);
    lv_obj_set_style_grid_row_dsc_array(cont, row_dsc, 0);

    create_select_item(arr, cont);

    // create menu entries
    create_btn_group_item(&btn_group_osd_visible, cont, 2, _lang("Show OSD"), _lang("Show"), _lang("Hide"), "", "", ROW_OSD_VISIBLE);
    create_label_item(cont, _lang("Adjust OSD Elements"), 1, ROW_ADJUST_OSD_ELEMENTS, 1);
    label_view_source = create_label_item(cont, _lang("View Source"), 1, ROW_VIEW_SOURCE, 3);
    create_btn_group_item(&btn_group_osd_orbit, cont, 3, _lang("Orbit"), _lang("Off"), _lang("Min"), _lang("Max"), "", ROW_OSD_ORBIT);
    create_btn_group_item(&btn_group_osd_mode, cont, 2, _lang("Layout"), "4x3", "16x9", "", "", ROW_OSD_MODE);
    create_btn_group_item(&btn_group_osd_startup_visibility, cont, 3, _lang("At Startup"), _lang("Show"), _lang("Hide"), _lang("Last"), "", ROW_OSD_STARTUP_VISIBILITY);
    create_btn_group_item(&btn_group_osd_hdmi, cont, 3, "On HDMI In", _lang("All"), _lang("Basic"), _lang("Off"), "", ROW_OSD_HDMI);
    create_label_item(cont, _lang("FC Font"), 1, ROW_OSD_FONT, 1);
    label_font = create_label_item(cont, "", 2, ROW_OSD_FONT, 3);
    create_label_item(cont, _lang("Font Color"), 1, ROW_OSD_FONT_COLOR, 1);
    label_font_color = create_label_item(cont, "", 2, ROW_OSD_FONT_COLOR, 3);
    snprintf(buf, sizeof(buf), "< %s", _lang("Back"));
    create_label_item(cont, buf, 1, ROW_BACK, 1);

    lv_obj_t *label_user_hint = lv_label_create(cont);
    // Kept to three lines so it fits under the font rows.
    snprintf(buf, sizeof(buf), "%s %s.\n%s, %s.",
             _lang("Note: The positioning preview will display all OSD elements. Some elements might"),
             _lang("not show during normal operation, depending on input source and conditions"),
             _lang("OSD Element positioning is based on a 1280x720 canvas"),
             _lang("Positions can be set for 4x3 and 16x9 modes separately"));
    lv_label_set_text(label_user_hint, buf);
    lv_obj_set_style_text_font(label_user_hint, UI_PAGE_LABEL_FONT, 0);
    lv_obj_set_style_text_align(label_user_hint, LV_TEXT_ALIGN_LEFT, 0);
    lv_obj_set_style_text_color(label_user_hint, lv_color_hex(TEXT_COLOR_DEFAULT), 0);
    lv_obj_set_style_pad_top(label_user_hint, UI_PAGE_TEXT_PAD, 0);
    lv_label_set_long_mode(label_user_hint, LV_LABEL_LONG_WRAP);
    lv_obj_set_grid_cell(label_user_hint, LV_GRID_ALIGN_STRETCH, 1, 5,
                         LV_GRID_ALIGN_START, ROW_USER_HINT, 2);

    // set ui values from settings
    btn_group_set_sel(&btn_group_osd_orbit, g_setting.osd.orbit);
    btn_group_set_sel(&btn_group_osd_mode, g_setting.osd.embedded_mode);
    btn_group_set_sel(&btn_group_osd_startup_visibility, g_setting.osd.startup_visibility);
    btn_group_set_sel(&btn_group_osd_hdmi, g_setting.osd.hdmi);
    btn_group_set_sel(&btn_group_osd_visible, g_setting.osd.is_visible ? 0 : 1);
    update_view_source_label();
    font_count = osd_font_list(font_names, OSD_FONT_LIST_MAX);
    update_font_labels();

    // Set OSD orbit
    lvgl_screen_orbit(g_setting.osd.orbit > 0);

    return page;
}

// when changing settings in the element position preview,
// this is used to reflect the changes on this settings page,
// in case the changed setting is visible here
void page_osd_update_ui_elements() {
    btn_group_set_sel(&btn_group_osd_mode, g_setting.osd.embedded_mode);
}

static void open_element_pos_preview() {
    if (SOURCE_HDZERO == g_source_info.source) {
        progress_bar.start = 1;
        HDZero_open(hdzero_effective_bw());
        app_switch_to_hdzero(true);
    } else if (SOURCE_HDMI_IN == g_source_info.source) {
        app_switch_to_hdmi_in();
    } else {
        app_switch_to_analog(g_source_info.source == SOURCE_AV_IN);
    }

    ui_osd_element_pos_on_enter();
    app_state_push(APP_STATE_OSD_ELEMENT_PREV);
}

static void view_source_after_dvr(uintptr_t unused) {
    (void)unused;
    if (g_app_state != APP_STATE_MAINMENU)
        return;
    g_autoscan_exit = true;
    app_exit_menu();
    app_state_push(APP_STATE_VIDEO);
}

static void page_osd_enter(void) {
    btn_group_set_sel(&btn_group_osd_visible, g_setting.osd.is_visible ? 0 : 1);
    update_view_source_label();
    // fonts may have been added from the phone app or a card swap
    font_count = osd_font_list(font_names, OSD_FONT_LIST_MAX);
    update_font_labels();
}

static void on_click(uint8_t key, int sel) {
    switch (sel) {

    case ROW_OSD_VISIBLE:
        osd_toggle();
        btn_group_set_sel(&btn_group_osd_visible, g_setting.osd.is_visible ? 0 : 1);
        break;

    case ROW_VIEW_SOURCE:
        // Leave the menu for the live picture, OSD as configured.
        submenu_exit();
        if (!dvr_defer_transition(view_source_after_dvr, 0))
            view_source_after_dvr(0);
        break;

    case ROW_OSD_FONT:
        next_font();
        update_font_labels();
        break;

    case ROW_OSD_FONT_COLOR:
        next_font_color();
        update_font_labels();
        break;

    case ROW_ADJUST_OSD_ELEMENTS:
        open_element_pos_preview();
        break;

    case ROW_OSD_STARTUP_VISIBILITY:
        btn_group_toggle_sel(&btn_group_osd_startup_visibility);
        g_setting.osd.startup_visibility = btn_group_get_sel(&btn_group_osd_startup_visibility);
        ini_putl("osd", "startup_visibility", g_setting.osd.startup_visibility, SETTING_INI);
        break;

    case ROW_OSD_HDMI:
        // Basic keeps battery, clock, fan, temperatures and DVR; it drops the
        // receiver elements (channel, link quality, antennas, latency).
        btn_group_toggle_sel(&btn_group_osd_hdmi);
        g_setting.osd.hdmi = btn_group_get_sel(&btn_group_osd_hdmi);
        ini_putl("osd", "hdmi", g_setting.osd.hdmi, SETTING_INI);
        break;

    case ROW_OSD_MODE:
        btn_group_toggle_sel(&btn_group_osd_mode);
        g_setting.osd.embedded_mode = btn_group_get_sel(&btn_group_osd_mode);
        ini_putl("osd", "embedded_mode", g_setting.osd.embedded_mode, SETTING_INI);
        osd_update_element_positions();
        break;

    case ROW_OSD_ORBIT:
        btn_group_toggle_sel(&btn_group_osd_orbit);
        g_setting.osd.orbit = btn_group_get_sel(&btn_group_osd_orbit);
        ini_putl("osd", "orbit", g_setting.osd.orbit, SETTING_INI);
        lvgl_screen_orbit(g_setting.osd.orbit > 0);
        break;

    default:
        break;
    }
}

page_pack_t pp_osd = {
    .p_arr = {
        .cur = 0,
        .max = ROW_COUNT},
    .name = "OSD",
    .create = page_osd_create,
    .enter = page_osd_enter,
    .exit = NULL,
    .on_created = NULL,
    .on_update = NULL,
    .on_roller = NULL,
    .on_click = on_click,
    .on_right_button = NULL,
};