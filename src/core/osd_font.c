// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "osd_font.h"

#include <dirent.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

#include <log/log.h>
#include <minIni.h>

#include "core/osd.h"
#include "core/settings.h"
#include "platform/paths.h"
#include "ui/page_common.h"

static pthread_mutex_t font_lock = PTHREAD_MUTEX_INITIALIZER;
static char font_name[OSD_FONT_NAME_MAX] = "";
static uint32_t font_color = OSD_FONT_WHITE;

bool osd_font_name_valid(const char *name) {
    size_t n = name ? strlen(name) : 0;
    if (n == 0 || n >= OSD_FONT_NAME_MAX || name[0] == '.' || name[0] == ' ')
        return false;
    for (size_t i = 0; i < n; i++) {
        char c = name[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == ' ' || c == '_' || c == '-' || c == '.'))
            return false;
    }
    return strstr(name, "..") == NULL;
}

bool osd_font_file_valid(const char *file) {
    if (!file || strlen(file) < 12)
        return false;
    for (int i = 0; i < 4; i++)
        if (file[i] < 'A' || file[i] > 'Z')
            return false;
    return strcmp(file + 4, "_000.bmp") == 0 || strcmp(file + 4, "_FHD_000.bmp") == 0;
}

void osd_font_dir(char *out, size_t size, const char *name) {
    snprintf(out, size, "%s/" OSD_FONT_DIR "/%s", path_extsd(), name);
}

static uint32_t parse_color(const char *s) {
    if (s[0] == '#')
        s++;
    char *end;
    unsigned long v = strtoul(s, &end, 16);
    if (end == s || *end || strlen(s) != 6)
        return OSD_FONT_WHITE;
    return (uint32_t)v & 0xFFFFFFu;
}

void osd_font_settings_load(void) {
    char name[OSD_FONT_NAME_MAX], col[16];
    ini_gets("osd", "font", "", name, sizeof(name), SETTING_INI);
    ini_gets("osd", "font_color", "FFFFFF", col, sizeof(col), SETTING_INI);
    pthread_mutex_lock(&font_lock);
    snprintf(font_name, sizeof(font_name), "%s", osd_font_name_valid(name) ? name : "");
    font_color = parse_color(col);
    pthread_mutex_unlock(&font_lock);
    LOGI("osd font: '%s' colour %06X", font_name, (unsigned)font_color);
}

void osd_font_get(char *name, size_t size, uint32_t *color) {
    pthread_mutex_lock(&font_lock);
    if (name)
        snprintf(name, size, "%s", font_name);
    if (color)
        *color = font_color;
    pthread_mutex_unlock(&font_lock);
}

static bool dir_has_sheet(const char *dir) {
    DIR *d = opendir(dir);
    if (!d)
        return false;
    struct dirent *e;
    bool found = false;
    while (!found && (e = readdir(d)) != NULL)
        found = osd_font_file_valid(e->d_name);
    closedir(d);
    return found;
}

static int cmp_name(const void *a, const void *b) {
    return strcasecmp((const char *)a, (const char *)b);
}

int osd_font_list(char names[][OSD_FONT_NAME_MAX], int max) {
    char root[256], dir[320];
    snprintf(root, sizeof(root), "%s/" OSD_FONT_DIR, path_extsd());
    DIR *d = opendir(root);
    if (!d)
        return 0;
    int n = 0;
    struct dirent *e;
    while (n < max && (e = readdir(d)) != NULL) {
        if (!osd_font_name_valid(e->d_name))
            continue;
        snprintf(dir, sizeof(dir), "%s/%s", root, e->d_name);
        if (dir_has_sheet(dir))
            snprintf(names[n++], OSD_FONT_NAME_MAX, "%s", e->d_name);
    }
    closedir(d);
    qsort(names, n, OSD_FONT_NAME_MAX, cmp_name);
    return n;
}

bool osd_font_select(const char *name, uint32_t color) {
    if (!name)
        name = "";
    if (name[0] && !osd_font_name_valid(name))
        return false;
    color &= 0xFFFFFFu;
    char col[8];
    snprintf(col, sizeof(col), "%06X", (unsigned)color);

    pthread_mutex_lock(&font_lock);
    bool changed = strcmp(font_name, name) != 0 || font_color != color;
    snprintf(font_name, sizeof(font_name), "%s", name);
    font_color = color;
    pthread_mutex_unlock(&font_lock);

    ini_puts("osd", "font", name, SETTING_INI);
    ini_puts("osd", "font_color", col, SETTING_INI);
    LOGI("osd font: selected '%s' colour %s", name, col);
    if (changed)
        osd_reload_fc_fonts();
    return true;
}

bool osd_font_delete(const char *name) {
    if (!osd_font_name_valid(name))
        return false;
    char dir[256], path[320];
    osd_font_dir(dir, sizeof(dir), name);
    DIR *d = opendir(dir);
    if (!d)
        return false;
    struct dirent *e;
    while ((e = readdir(d)) != NULL) {
        if (strcmp(e->d_name, ".") == 0 || strcmp(e->d_name, "..") == 0)
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, e->d_name);
        unlink(path);
    }
    closedir(d);
    bool ok = rmdir(dir) == 0;

    char cur[OSD_FONT_NAME_MAX];
    uint32_t color;
    osd_font_get(cur, sizeof(cur), &color);
    if (strcmp(cur, name) == 0)
        osd_font_select("", color);
    return ok;
}
