// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#include "ui/ui_theme.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <log/log.h>
#include <minIni.h>

#include "../conf/ui.h"
#include "core/settings.h"
#include "platform/paths.h"
#include "ui/page_common.h"

#define CUSTOM_SECTION "theme_custom"
#define CUSTOM_NAME_MAX 32
#define THEME_FILE_MAX 4096

typedef struct {
    uint32_t bar_bg;
    uint32_t panel_bg;
    uint32_t primary;
    uint32_t menu_border;
    uint32_t select_bg;
    uint32_t slider_active;
    uint32_t title_text;
    uint32_t go;        // focused scan button
    uint32_t go_bright; // progress bar highlight
    uint32_t go_dim;    // progress bar base
} ui_theme_t;

// Keys of the theme file, in the order of ui_theme_t.
static const char *const color_keys[] = {
    "bar_bg", "panel_bg", "primary", "menu_border", "select_bg",
    "slider_active", "title_text", "go", "go_bright", "go_dim",
};
#define COLOR_KEY_COUNT (sizeof(color_keys) / sizeof(color_keys[0]))

static ui_theme_t themes[UI_THEME_COUNT] = {
    [UI_THEME_HDZERO] = {
        .bar_bg = 0x131313,
        .panel_bg = 0x202020,
        .primary = 0xF44336, // lv_palette_main(LV_PALETTE_RED)
        .menu_border = 0xFF0000,
        .select_bg = UI_STYLE_SELECT_BG_COLOR,
        .slider_active = 0x00FF00,
        .title_text = TEXT_COLOR_DEFAULT,
        .go = 0x00A000,
        .go_bright = 0x00FF00,
        .go_dim = 0x008000,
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
        .go = 0xDB4345,
        .go_bright = 0xFF4D00,
        .go_dim = 0xA82D2F,
    },
    // filled from setting.ini by load_custom()
    [UI_THEME_CUSTOM] = {0},
};

static uint32_t *color_slot(ui_theme_t *t, size_t i) {
    uint32_t *slots[] = {&t->bar_bg, &t->panel_bg, &t->primary, &t->menu_border, &t->select_bg,
                         &t->slider_active, &t->title_text, &t->go, &t->go_bright, &t->go_dim};
    return slots[i];
}

// "#RRGGBB", "RRGGBB" or "0xRRGGBB"
static bool parse_color(const char *v, uint32_t *out) {
    while (*v == ' ' || *v == '\t' || *v == '"')
        v++;
    if (*v == '#')
        v++;
    else if (v[0] == '0' && (v[1] == 'x' || v[1] == 'X'))
        v += 2;
    int n = 0;
    while (isxdigit((unsigned char)v[n]))
        n++;
    if (n != 6)
        return false;
    for (const char *e = v + 6; *e; e++)
        if (*e != ' ' && *e != '\t' && *e != '"' && *e != '\r')
            return false;
    char hex[7];
    memcpy(hex, v, 6);
    hex[6] = 0;
    *out = (uint32_t)strtoul(hex, NULL, 16);
    return true;
}

static bool custom_loaded = false;

// Read once: colours are applied when the menus are built at boot.
static void load_custom(void) {
    ui_theme_t *t = &themes[UI_THEME_CUSTOM];
    *t = themes[UI_THEME_FPV_REBELS];
    for (size_t i = 0; i < COLOR_KEY_COUNT; i++) {
        char v[16];
        uint32_t c;
        ini_gets(CUSTOM_SECTION, color_keys[i], "", v, sizeof(v), SETTING_INI);
        if (v[0] && parse_color(v, &c))
            *color_slot(t, i) = c;
    }
    custom_loaded = true;
}

static const ui_theme_t *cur(void) {
    int id = g_setting.theme.id;
    if (id < 0 || id >= UI_THEME_COUNT)
        id = UI_THEME_HDZERO;
    if (id == UI_THEME_CUSTOM && !custom_loaded)
        load_custom();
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

lv_color_t theme_go(void) { return lv_color_hex(cur()->go); }
lv_color_t theme_go_bright(void) { return lv_color_hex(cur()->go_bright); }
lv_color_t theme_go_dim(void) { return lv_color_hex(cur()->go_dim); }

/* ------------------------------------------------------------------ */
/* Custom theme file                                                   */
/* ------------------------------------------------------------------ */

static void set_err(char *err, size_t size, const char *msg) {
    if (err && size)
        snprintf(err, size, "%s", msg);
}

bool theme_custom_save_text(const char *text, char *err, size_t err_size) {
    uint32_t colors[COLOR_KEY_COUNT];
    bool have[COLOR_KEY_COUNT] = {false};
    char name[CUSTOM_NAME_MAX + 1] = "";
    int found = 0;

    if (!text || strlen(text) > THEME_FILE_MAX) {
        set_err(err, err_size, "theme file too large");
        return false;
    }

    for (const char *line = text; *line;) {
        size_t len = strcspn(line, "\r\n");
        char buf[128];
        if (len < sizeof(buf)) {
            memcpy(buf, line, len);
            buf[len] = 0;
            char *eq = strchr(buf, '=');
            if (buf[0] != ';' && buf[0] != '#' && buf[0] != '[' && eq) {
                *eq = 0;
                char *key = buf, *val = eq + 1;
                while (*key == ' ' || *key == '\t')
                    key++;
                for (char *e = key + strlen(key); e > key && (e[-1] == ' ' || e[-1] == '\t');)
                    *--e = 0;
                if (strcmp(key, "name") == 0) {
                    while (*val == ' ')
                        val++;
                    size_t n = 0;
                    for (const char *c = val; *c && n < CUSTOM_NAME_MAX; c++)
                        if (*c >= 0x20 && *c < 0x7F && *c != '"' && *c != '\\' && *c != ';' && *c != '=')
                            name[n++] = *c;
                    name[n] = 0;
                } else {
                    for (size_t i = 0; i < COLOR_KEY_COUNT; i++) {
                        if (strcmp(key, color_keys[i]) == 0 && parse_color(val, &colors[i])) {
                            if (!have[i])
                                found++;
                            have[i] = true;
                        }
                    }
                }
            }
        }
        line += len;
        while (*line == '\r' || *line == '\n')
            line++;
    }

    if (!found) {
        set_err(err, err_size, "no colours found in the theme file");
        return false;
    }

    // replace the whole section, so keys missing from this file fall back
    // to the FPV Rebels colours rather than an older upload's
    ini_puts(CUSTOM_SECTION, NULL, NULL, SETTING_INI);
    ini_puts(CUSTOM_SECTION, "name", name[0] ? name : "Custom", SETTING_INI);
    for (size_t i = 0; i < COLOR_KEY_COUNT; i++) {
        if (!have[i])
            continue;
        char v[8];
        snprintf(v, sizeof(v), "#%06X", (unsigned)(colors[i] & 0xFFFFFF));
        ini_puts(CUSTOM_SECTION, color_keys[i], v, SETTING_INI);
    }
    LOGI("theme: saved custom theme \"%s\" (%d colours)", name[0] ? name : "Custom", found);
    return true;
}

bool theme_custom_import_sd(void) {
    char path[256], done[256];
    snprintf(path, sizeof(path), "%s/theme.ini", path_extsd());
    snprintf(done, sizeof(done), "%s/theme-imported.ini", path_extsd());

    FILE *f = fopen(path, "rb");
    if (!f)
        return false;
    char *buf = malloc(THEME_FILE_MAX + 2);
    if (!buf) {
        fclose(f);
        return false;
    }
    size_t n = fread(buf, 1, THEME_FILE_MAX + 1, f);
    fclose(f);
    buf[n] = 0;

    char err[64] = "";
    bool ok = n <= THEME_FILE_MAX && theme_custom_save_text(buf, err, sizeof(err));
    free(buf);
    if (!ok) {
        LOGW("theme: %s not imported (%s)", path, err[0] ? err : "too large");
        return false;
    }
    remove(done);
    if (rename(path, done) != 0)
        LOGW("theme: imported %s but could not rename it", path);
    return true;
}

void theme_custom_name(char *out, size_t size) {
    ini_gets(CUSTOM_SECTION, "name", "Custom", out, (int)size, SETTING_INI);
    if (!out[0])
        snprintf(out, size, "Custom");
}
