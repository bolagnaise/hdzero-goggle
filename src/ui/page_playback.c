#include "page_playback.h"

#include <ctype.h>
#include <dirent.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

#include <log/log.h>

#include "../conf/ui.h"

#include "common.hh"
#include "core/app_state.h"
#include "core/osd.h"
#include "lang/language.h"
#include "record/record_definitions.h"
#include "ui/page_common.h"
#include "ui/ui_player.h"
#include "ui/ui_style.h"
#include "util/filesystem.h"
#include "util/math.h"
#include "util/sdcard.h"
#include "util/system.h"
#if defined(EMULATOR_BUILD)
// Emulator: point the DVR folder at a local mock directory so you can drop a copy
// of your goggle's DCIM/100HDZRO/ folder (videos + .jpg thumbnails + .star.txt)
// anywhere and test playback on the desktop. Set HDZ_MEDIA_DIR (MUST end with
// '/'); defaults to ./mock-sd/ relative to the working directory.
static inline const char *emu_media_dir(void) {
    const char *d = getenv("HDZ_MEDIA_DIR");
    return (d && *d) ? d : "mock-sd/";
}
#define MEDIA_FILES_DIR emu_media_dir()
#else
#define MEDIA_FILES_DIR REC_diskPATH REC_packPATH // "/mnt/extsd/movies" --> "/mnt/extsd" "/movies/"
#endif
bool status_displayed = false;
lv_obj_t *status;
LV_IMG_DECLARE(img_star);
LV_IMG_DECLARE(img_arrow1);

static lv_coord_t col_dsc[] = {UI_PLAYBACK_COLS};
static lv_coord_t row_dsc[] = {UI_PLAYBACK_ROWS};

static media_db_t media_db;
static pb_ui_item_t pb_ui[ITEMS_LAYOUT_CNT];

/**
 * Displays the status message box.
 */
static void page_playback_open_status_box(const char *title, const char *text) {
    status_displayed = true;
    lv_label_set_text(lv_msgbox_get_title(status), title);
    lv_label_set_text(lv_msgbox_get_text(status), text);
    lv_obj_clear_flag(status, LV_OBJ_FLAG_HIDDEN);
}
/**
 * Cancel operation.
 */
static void page_playback_cancel() {
}

static bool page_playback_close_status_box() {
    lv_obj_add_flag(status, LV_OBJ_FLAG_HIDDEN);
    status_displayed = false;
    return status_displayed;
}

static void page_playback_on_click(uint8_t key, int sel) {
    pb_key(key);
}

// Batch delete: the first file of a range is remembered by its label so it
// survives list refreshes. Empty means no range is being selected.
static char range_anchor[64] = "";
static lv_obj_t *help_label = NULL;

// The help line also shows the batch-delete start while one is marked, so
// the mark is never left set invisibly.
static void update_help_label(void) {
    if (!help_label)
        return;
    char buf[192];
    if (range_anchor[0])
        snprintf(buf, sizeof(buf), "*%s\n**%s %s. %s", _lang("Long press the Enter button to exit"),
                 _lang("Batch delete starts at"), range_anchor,
                 _lang("Long press the Func button on the last file"));
    else
        snprintf(buf, sizeof(buf), "*%s\n**%s", _lang("Long press the Enter button to exit"),
                 _lang("Long press the Func button to delete (or batch delete)"));
    lv_label_set_text(help_label, buf);
}

static lv_obj_t *page_playback_create(lv_obj_t *parent, panel_arr_t *arr) {
    char buf[128];
    lv_obj_t *page = lv_menu_page_create(parent, NULL);
    lv_obj_clear_flag(page, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(page, UI_PAGE_VIEW_SIZE);
    lv_obj_add_style(page, &style_subpage, LV_PART_MAIN);

    lv_obj_t *section = lv_menu_section_create(page);
    lv_obj_add_style(section, &style_submenu, LV_PART_MAIN);
    lv_obj_set_size(section, UI_PAGE_VIEW_SIZE);
#if HDZBOXPRO
    lv_obj_set_style_pad_top(section, 68, 0);
#endif
    snprintf(buf, sizeof(buf), "%s:", _lang("Playback"));
    create_text(NULL, section, false, buf, LV_MENU_ITEM_BUILDER_VARIANT_2);

    lv_obj_t *cont = lv_obj_create(section);
    lv_obj_set_size(cont, UI_PAGE_VIEW_SIZE);
    lv_obj_clear_flag(cont, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_style(cont, &style_context, LV_PART_MAIN);
#if defined(HDZGOGGLE) || defined(HDZGOGGLE2)
    // The section's left padding is inside the fixed page width. Shift the
    // whole FHD content block by one gap so its third tile stays in bounds.
    lv_obj_set_style_translate_x(cont, -ITEM_GAP_W, 0);
#endif

    for (uint32_t pos = 0; pos < ITEMS_LAYOUT_CNT; pos++) {
        pb_ui[pos]._img = lv_img_create(cont);
        lv_obj_set_size(pb_ui[pos]._img, UI_PAGE_PLAYBACK_ITEM_PREVIEW_W, UI_PAGE_PLAYBACK_ITEM_PREVIEW_H);
        lv_obj_add_flag(pb_ui[pos]._img, LV_OBJ_FLAG_HIDDEN);
        lv_obj_add_style(pb_ui[pos]._img, &style_pb_dark, LV_PART_MAIN);

        pb_ui[pos]._arrow = lv_img_create(cont);
        lv_img_set_src(pb_ui[pos]._arrow, &img_arrow1);
        lv_obj_add_flag(pb_ui[pos]._arrow, LV_OBJ_FLAG_HIDDEN);

        pb_ui[pos]._star = lv_img_create(cont);
        lv_img_set_src(pb_ui[pos]._star, &img_star);
        lv_obj_add_flag(pb_ui[pos]._star, LV_OBJ_FLAG_HIDDEN);

        pb_ui[pos]._label = lv_label_create(cont);
        lv_obj_set_style_text_font(pb_ui[pos]._label, UI_PAGE_TEXT_FONT, 0);
        lv_obj_set_style_text_color(pb_ui[pos]._label, lv_color_hex(TEXT_COLOR_DEFAULT), 0);
        lv_label_set_long_mode(pb_ui[pos]._label, LV_LABEL_LONG_SCROLL_CIRCULAR);
        lv_obj_set_style_text_align(pb_ui[pos]._label, LV_TEXT_ALIGN_CENTER, 0);
        lv_obj_add_flag(pb_ui[pos]._label, LV_OBJ_FLAG_HIDDEN);

        pb_ui[pos].x = pos % ITEMS_LAYOUT_COLS;
        pb_ui[pos].y = (uint32_t)((double)(pos) / (double)(ITEMS_LAYOUT_COLS));

        pb_ui[pos].x = PB_X_START + pb_ui[pos].x * (UI_PAGE_PLAYBACK_ITEM_PREVIEW_W + ITEM_GAP_W);
        pb_ui[pos].y = PB_Y_START + pb_ui[pos].y * (UI_PAGE_PLAYBACK_ITEM_PREVIEW_H + ITEM_GAP_H);
        pb_ui[pos].state = ITEM_STATE_INVISIBLE;

        lv_obj_set_pos(pb_ui[pos]._img, pb_ui[pos].x + (ITEM_GAP_W >> 1), pb_ui[pos].y);

        lv_obj_set_pos(pb_ui[pos]._arrow, pb_ui[pos].x + (UI_PAGE_PLAYBACK_ITEM_PREVIEW_W >> 2) - 10,
                       pb_ui[pos].y + UI_PAGE_PLAYBACK_ITEM_PREVIEW_H + 10);

        lv_obj_set_pos(pb_ui[pos]._star, pb_ui[pos].x + 5, pb_ui[pos].y);

        lv_obj_set_pos(pb_ui[pos]._label, pb_ui[pos].x + (UI_PAGE_PLAYBACK_ITEM_PREVIEW_W >> 2) + ITEM_GAP_W,
                       pb_ui[pos].y + UI_PAGE_PLAYBACK_ITEM_PREVIEW_H + 10);
    }

    lv_obj_t *label = lv_label_create(cont);
    help_label = label;
    update_help_label();
    lv_obj_set_style_text_font(label, UI_PAGE_LABEL_FONT, 0);
    lv_obj_set_style_text_align(label, LV_TEXT_ALIGN_LEFT, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(TEXT_COLOR_DEFAULT), 0);
    lv_label_set_long_mode(label, LV_LABEL_LONG_WRAP);
    lv_obj_set_pos(label, 10, 700);
    status = create_msgbox_item("Status", "None");
    lv_obj_add_flag(status, LV_OBJ_FLAG_HIDDEN);
    return page;
}

static void show_pb_item(uint8_t pos, char *label, bool star) {
    char fname[256];
    if (pb_ui[pos].state == ITEM_STATE_INVISIBLE) {
        lv_obj_add_flag(pb_ui[pos]._img, LV_OBJ_FLAG_HIDDEN);
        lv_obj_add_flag(pb_ui[pos]._label, LV_OBJ_FLAG_HIDDEN);
        lv_obj_add_flag(pb_ui[pos]._arrow, LV_OBJ_FLAG_HIDDEN);
        lv_obj_add_flag(pb_ui[pos]._star, LV_OBJ_FLAG_HIDDEN);
        return;
    }

    lv_label_set_text(pb_ui[pos]._label, label);
    lv_obj_clear_flag(pb_ui[pos]._label, LV_OBJ_FLAG_HIDDEN);

    // Leaving the last two characters out of the measurement shifts the label
    // right, roughly by the ITEM_GAP_W / 2 the thumbnail is drawn in. Clamp so
    // a label of two characters or fewer cannot wrap the unsigned length.
    const size_t labelLen = strlen(label);
    const lv_coord_t labelW = lv_txt_get_width(label, labelLen > 2 ? labelLen - 2 : 0, &lv_font_montserrat_26, 0, 0);
    const lv_coord_t labelPosX = pb_ui[pos].x + (UI_PAGE_PLAYBACK_ITEM_PREVIEW_W - labelW) / 2;
    const lv_coord_t labelPosY = pb_ui[pos].y + UI_PAGE_PLAYBACK_ITEM_PREVIEW_H + 10;
    lv_obj_set_pos(pb_ui[pos]._label, labelPosX, labelPosY);
    lv_obj_set_pos(pb_ui[pos]._arrow, labelPosX - lv_obj_get_width(pb_ui[pos]._arrow) - 5, labelPosY);

    snprintf(fname, sizeof(fname), "%s/%s." REC_packJPG, TMP_DIR, label);
    if (fs_file_exists(fname))
        snprintf(fname, sizeof(fname), "A:%s/%s." REC_packJPG, TMP_DIR, label);
    else
        osd_resource_path(fname, "%s", OSD_RESOURCE_720, DEF_VIDEOICON);
    lv_img_set_src(pb_ui[pos]._img, fname);

    if (pb_ui[pos].state == ITEM_STATE_HIGHLIGHT) {
        lv_obj_remove_style(pb_ui[pos]._img, &style_pb_dark, LV_PART_MAIN);
        lv_obj_add_style(pb_ui[pos]._img, &style_pb, LV_PART_MAIN);
        lv_obj_clear_flag(pb_ui[pos]._arrow, LV_OBJ_FLAG_HIDDEN);
    } else {
        lv_obj_remove_style(pb_ui[pos]._img, &style_pb, LV_PART_MAIN);
        lv_obj_add_style(pb_ui[pos]._img, &style_pb_dark, LV_PART_MAIN);
        lv_obj_add_flag(pb_ui[pos]._arrow, LV_OBJ_FLAG_HIDDEN);
    }

    if (star) {
        lv_obj_clear_flag(pb_ui[pos]._star, LV_OBJ_FLAG_HIDDEN);
    } else {
        lv_obj_add_flag(pb_ui[pos]._star, LV_OBJ_FLAG_HIDDEN);
    }

    lv_obj_clear_flag(pb_ui[pos]._img, LV_OBJ_FLAG_HIDDEN);
}

int get_videofile_cnt() {
    return media_db.count;
}

void clear_videofile_cnt() {
    media_db.count = 0;
    media_db.cur_sel = 0;
}

static media_file_node_t *get_list(int seq) {
    int seq_reserve = media_db.count - 1 - seq;
    return &media_db.list[seq_reserve];
}

static bool get_seleteced(int seq, char *fname) {
    media_file_node_t *pnode = get_list(seq);
    if (!pnode)
        return false;
    sprintf(fname, "%s%s", MEDIA_FILES_DIR, pnode->filename);
    return true;
}

int hot_alphasort(const struct dirent **a, const struct dirent **b) {
    const bool a_hot = strncmp((*a)->d_name, REC_hotPREFIX, 4) == 0;
    const bool b_hot = strncmp((*b)->d_name, REC_hotPREFIX, 4) == 0;
    if (a_hot && !b_hot) {
        return -1;
    }
    if (!a_hot && b_hot) {
        return 1;
    }
    return strcoll((*a)->d_name, (*b)->d_name);
}

static bool dvr_has_stars(const char *filename) {
    char star_file[256] = "";
    int count = snprintf(star_file, sizeof(star_file), "%s" REC_starSUFFIX, filename);

    return fs_file_exists(star_file);
}

static int walk_sdcard() {
    char fname[512];

    media_db.count = 0;
    media_db.cur_sel = 0;

    struct dirent **namelist;
    int count = scandir(MEDIA_FILES_DIR, &namelist, NULL, hot_alphasort);
    if (count == -1) {
        return 0;
    }

    for (size_t i = 0; i < count; i++) {
        struct dirent *in_file = namelist[i];
        if (in_file->d_name[0] == '.') {
            continue;
        }

        const char *dot = strrchr(in_file->d_name, '.');
        if (dot == NULL) {
            // '.' not found
            continue;
        }

        if (strcasecmp(dot, "." REC_packTS) != 0 && strcasecmp(dot, "." REC_packMP4) != 0) {
            continue;
        }

        snprintf(fname, sizeof(fname), "%s%s", MEDIA_FILES_DIR, in_file->d_name);

        long size = fs_filesize(fname);
        size >>= 20; // in MB
        if (size < 5) {
            // skip small files
            continue;
        }

        if (media_db.count >= MAX_VIDEO_FILES) {
            LOGI("max video file cnt reached %d,skipped", MAX_VIDEO_FILES);
            continue;
        }

        media_file_node_t *pnode = &media_db.list[media_db.count];
        ZeroMemory(pnode->filename, sizeof(pnode->filename));
        ZeroMemory(pnode->label, sizeof(pnode->label));
        ZeroMemory(pnode->ext, sizeof(pnode->ext));
        strcpy(pnode->filename, in_file->d_name);
        strncpy(pnode->label, in_file->d_name, dot - in_file->d_name);
        strcpy(pnode->ext, dot + 1);
        pnode->star = dvr_has_stars(fname);

        pnode->size = size;

        LOGI("%d: %s-%dMB", media_db.count, pnode->filename, size);

        media_db.count++;
    }

    for (size_t i = 0; i < count; i++) {
        free(namelist[i]);
    }
    free(namelist);

    // copy all thumbnail files to /tmp
    snprintf(fname, sizeof(fname), "cp %s*." REC_packJPG " %s", MEDIA_FILES_DIR, TMP_DIR);
    system_exec(fname);

    return media_db.count;
}

static int find_next_available_hot_index() {
    DIR *fd = opendir(MEDIA_FILES_DIR);
    if (!fd) {
        return 1;
    }

    int result = 0;
    struct dirent *in_file;
    while ((in_file = readdir(fd))) {
        if (in_file->d_name[0] == '.' || strncmp(in_file->d_name, REC_hotPREFIX, 4) != 0) {
            continue;
        }

        const char *dot = strrchr(in_file->d_name, '.');
        if (dot == NULL) {
            // '.' not found
            continue;
        }

        if (strcasecmp(dot, "." REC_packTS) != 0 && strcasecmp(dot, "." REC_packMP4) != 0) {
            continue;
        }

        int index = 0;
        if (sscanf(in_file->d_name, REC_packHotPREFIX "%d", &index) != 1) {
            continue;
        }

        if (index > result) {
            result = index;
        }
    }
    closedir(fd);

    return result + 1;
}

static void update_page() {
    uint32_t const page_num = (uint32_t)floor((double)media_db.cur_sel / ITEMS_LAYOUT_CNT);
    uint32_t const end_pos = media_db.count - page_num * ITEMS_LAYOUT_CNT;
    uint32_t const cur_pos = media_db.cur_sel - page_num * ITEMS_LAYOUT_CNT;

    for (uint8_t i = 0; i < ITEMS_LAYOUT_CNT; i++) {
        uint32_t seq = i + page_num * ITEMS_LAYOUT_CNT;
        if (seq < media_db.count) {
            media_file_node_t *pnode = get_list(seq);
            if (!pnode) {
                perror("update_page failed.");
                return;
            }

            if (i < cur_pos)
                pb_ui[i].state = ITEM_STATE_NORMAL;
            else if (i == cur_pos)
                pb_ui[i].state = ITEM_STATE_HIGHLIGHT;
            else if (i < end_pos)
                pb_ui[i].state = ITEM_STATE_NORMAL;
            else
                pb_ui[i].state = ITEM_STATE_INVISIBLE;

            show_pb_item(i, pnode->label, pnode->star);
        } else {
            pb_ui[i].state = ITEM_STATE_INVISIBLE;
            show_pb_item(i, NULL, false);
        }
    }
}

static void update_item(uint8_t cur_pos, uint8_t lst_pos) {
    if (cur_pos == lst_pos) {
        return;
    }

    lv_obj_clear_flag(pb_ui[cur_pos]._arrow, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_style(pb_ui[cur_pos]._img, &style_pb_dark, LV_PART_MAIN);
    lv_obj_add_style(pb_ui[cur_pos]._img, &style_pb, LV_PART_MAIN);

    lv_obj_add_flag(pb_ui[lst_pos]._arrow, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_style(pb_ui[lst_pos]._img, &style_pb, LV_PART_MAIN);
    lv_obj_add_style(pb_ui[lst_pos]._img, &style_pb_dark, LV_PART_MAIN);
}

static void mark_video_file(int const seq) {
    media_file_node_t const *const pnode = get_list(seq);
    if (!pnode) {
        return;
    }
    if (strncmp(pnode->filename, REC_hotPREFIX, 4) == 0) {
        // file already marked hot
        return;
    }

    const int index = find_next_available_hot_index();

    // Room for three full paths: a long ELRS label must not cut a command short.
    char cmd[1024];
    char newLabel[68];
    snprintf(newLabel, sizeof(newLabel), "%s%s", REC_hotPREFIX, pnode->label);

    snprintf(cmd, sizeof(cmd), "mv %s%s %s%s.%s", MEDIA_FILES_DIR, pnode->filename, MEDIA_FILES_DIR, newLabel, pnode->ext);
    system_exec(cmd);
    snprintf(cmd, sizeof(cmd), "mv %s%s." REC_packJPG " %s%s." REC_packJPG, MEDIA_FILES_DIR, pnode->label, MEDIA_FILES_DIR, newLabel);
    system_exec(cmd);
    snprintf(cmd, sizeof(cmd), "mv %s%s" REC_starSUFFIX " %s%s.%s" REC_starSUFFIX, MEDIA_FILES_DIR, pnode->filename, MEDIA_FILES_DIR, newLabel, pnode->ext);
    system_exec(cmd);
    snprintf(cmd, sizeof(cmd), "[ -f %s%s." REC_osdFileTYPE " ] && mv %s%s." REC_osdFileTYPE " %s%s." REC_osdFileTYPE, MEDIA_FILES_DIR, pnode->label, MEDIA_FILES_DIR, pnode->label, MEDIA_FILES_DIR, newLabel);
    system_exec(cmd);
    snprintf(cmd, sizeof(cmd), "[ -f %s%s." REC_srtFileTYPE " ] && mv %s%s." REC_srtFileTYPE " %s%s." REC_srtFileTYPE, MEDIA_FILES_DIR, pnode->label, MEDIA_FILES_DIR, pnode->label, MEDIA_FILES_DIR, newLabel);
    system_exec(cmd);

    walk_sdcard();
    media_db.cur_sel = constrain(seq, 0, (media_db.count - 1));
    update_page();
}

static void delete_video_file(int seq) {
    media_file_node_t const *const pnode = get_list(seq);
    if (!pnode) {
        LOGE("delete_video_file failed. (PNODE ERROR)");
        return;
    }

    char cmd[128];
    snprintf(cmd, sizeof(cmd), "rm %s%s.*", MEDIA_FILES_DIR, pnode->label);

    if (system_exec(cmd) != -1) {
        walk_sdcard();
        sdcard_update_free_size(); // refresh cached free space shown in the status bar
        media_db.cur_sel = constrain(seq, 0, (media_db.count - 1));
        update_page();
        LOGD("delete_video_file successful.");
    } else {
        LOGE("delete_video_file failed.");
    }
}

static bool status_is_range = false;

static int find_seq_by_label(const char *label) {
    for (int seq = 0; seq < media_db.count; seq++) {
        media_file_node_t const *pnode = get_list(seq);
        if (pnode && strcmp(pnode->label, label) == 0)
            return seq;
    }
    return -1;
}

static bool is_protected(media_file_node_t const *pnode) {
    // Favourites (hot_) are never removed by a batch delete.
    return strncmp(pnode->filename, REC_hotPREFIX, strlen(REC_hotPREFIX)) == 0;
}

static int range_count(int a, int b, int *skipped) {
    int lo = a < b ? a : b, hi = a < b ? b : a, n = 0;
    *skipped = 0;
    for (int seq = lo; seq <= hi; seq++) {
        media_file_node_t const *pnode = get_list(seq);
        if (!pnode)
            continue;
        if (is_protected(pnode))
            (*skipped)++;
        else
            n++;
    }
    return n;
}

static void delete_video_range(int a, int b) {
    int lo = a < b ? a : b, hi = a < b ? b : a;
    int total = hi - lo + 1;
    char(*labels)[64] = calloc(total, sizeof(*labels));
    if (!labels)
        return;

    int n = 0;
    for (int seq = lo; seq <= hi; seq++) {
        media_file_node_t const *pnode = get_list(seq);
        if (pnode && !is_protected(pnode))
            snprintf(labels[n++], sizeof(labels[0]), "%s", pnode->label);
    }

    char cmd[160];
    for (int i = 0; i < n; i++) {
        snprintf(cmd, sizeof(cmd), "rm -f %s%s.*", MEDIA_FILES_DIR, labels[i]);
        system_exec(cmd);
    }
    free(labels);
    LOGI("batch delete: removed %d files", n);

    walk_sdcard();
    sdcard_update_free_size();
    media_db.cur_sel = constrain(lo, 0, (media_db.count - 1));
    update_page();
}

static void page_playback_exit() {
    range_anchor[0] = 0;
    update_help_label();
    page_playback_close_status_box();
    clear_videofile_cnt();
    update_page();
}

static void page_playback_enter() {
    const int ret = walk_sdcard();
    update_page();

    if (ret == 0) {
        // no files found, back out
        submenu_exit();
    }
}

void pb_key(uint8_t const key) {
    static bool done = true;
    static uint8_t state = 0; // 0= select video files, 1=playback
    static bool status_deleting = false;
    char fname[128];
    uint32_t cur_page_num, lst_page_num;
    uint8_t cur_pos, lst_pos;

    if (state == 1) {
        if (mplayer_on_key(key)) {
            state = 0;
            app_state_push(APP_STATE_SUBMENU);
        }
        return;
    }

    if (!key || !media_db.count || (!done && status_displayed && !status_deleting)) {
        return;
    }
    char text[256];
    done = false;
    switch (key) {
    case DIAL_KEY_UP: // up
        if (status_displayed) {
            page_playback_close_status_box();
            break;
        }
        lst_page_num = (uint32_t)floor((double)media_db.cur_sel / ITEMS_LAYOUT_CNT);
        lst_pos = media_db.cur_sel - lst_page_num * ITEMS_LAYOUT_CNT;

        if (media_db.cur_sel == (media_db.count - 1)) {
            media_db.cur_sel = 0;
        } else {
            media_db.cur_sel++;
        }

        cur_page_num = (uint32_t)floor((double)media_db.cur_sel / ITEMS_LAYOUT_CNT);
        cur_pos = media_db.cur_sel - cur_page_num * ITEMS_LAYOUT_CNT;

        if (lst_page_num == cur_page_num) {
            update_item(cur_pos, lst_pos);
        } else {
            update_page();
        }
        break;

    case DIAL_KEY_DOWN: // down
        if (status_displayed) {
            page_playback_close_status_box();
            break;
        }
        lst_page_num = (uint32_t)floor((double)media_db.cur_sel / ITEMS_LAYOUT_CNT);
        lst_pos = media_db.cur_sel - lst_page_num * ITEMS_LAYOUT_CNT;

        if (media_db.cur_sel) {
            media_db.cur_sel--;
        } else {
            media_db.cur_sel = (media_db.count - 1);
        }

        cur_page_num = (uint32_t)floor((double)media_db.cur_sel / ITEMS_LAYOUT_CNT);
        cur_pos = media_db.cur_sel - cur_page_num * ITEMS_LAYOUT_CNT;

        if (lst_page_num == cur_page_num) {
            update_item(cur_pos, lst_pos);
        } else {
            update_page();
        }
        break;

    case DIAL_KEY_CLICK: // Enter
        if (status_displayed) {
            if (status_is_range) {
                int anchor = find_seq_by_label(range_anchor);
                if (anchor >= 0)
                    delete_video_range(anchor, media_db.cur_sel);
                range_anchor[0] = 0;
                update_help_label();
            } else {
                delete_video_file(media_db.cur_sel);
            }
            status_deleting = page_playback_close_status_box();
        } else if (get_seleteced(media_db.cur_sel, fname)) {
            mplayer_file(fname);
            state = 1;
            app_state_push(APP_STATE_PLAYBACK);
        }
        break;

    case DIAL_KEY_PRESS: // long press
        status_deleting = page_playback_close_status_box();
        page_playback_exit();
        break;

    case RIGHT_KEY_CLICK:
        if (status_displayed) {
            if (!status_is_range) {
                // Mark this file as the first of a range to delete.
                media_file_node_t const *pnode = get_list(media_db.cur_sel);
                if (pnode)
                    snprintf(range_anchor, sizeof(range_anchor), "%s", pnode->label);
                update_help_label();
            } else {
                range_anchor[0] = 0;
                update_help_label();
            }
            status_deleting = page_playback_close_status_box();
        } else {
            mark_video_file(media_db.cur_sel);
        }
        break;

    case RIGHT_KEY_PRESS:
        if (!status_displayed) {
            int anchor = range_anchor[0] ? find_seq_by_label(range_anchor) : -1;
            if (anchor >= 0 && anchor != media_db.cur_sel) {
                int skipped = 0;
                int n = range_count(anchor, media_db.cur_sel, &skipped);
                char title[96];
                snprintf(title, sizeof(title), "DELETE %d files from %s to here?", n, range_anchor);
                if (skipped)
                    snprintf(text, sizeof(text), "%d favourite(s) will be kept.\nClick center of dial to delete.\nClick function or scroll to cancel.", skipped);
                else
                    snprintf(text, sizeof(text), "%s", "Click center of dial to delete.\nClick function or scroll to cancel.");
                status_is_range = true;
                page_playback_open_status_box(title, text);
            } else {
                range_anchor[0] = 0;
                update_help_label();
                snprintf(text, sizeof(text), "%s", "Click center of dial to delete this file.\nClick function to mark it as the FIRST file of a batch,\nthen long press function on the LAST file.\nScroll to exit.");
                status_is_range = false;
                page_playback_open_status_box("Are you sure you want to DELETE the file", text);
            }
            status_deleting = true;
        } else {
            page_playback_close_status_box();
        }
        break;
        done = true;
    }
}
static void page_playback_on_roller(uint8_t key) {
    pb_key(key);
}

static void page_playback_on_right_button(bool is_short) {
    pb_key(is_short ? RIGHT_KEY_CLICK : RIGHT_KEY_PRESS);
}

page_pack_t pp_playback = {
    .name = "Playback",
    .create = page_playback_create,
    .enter = page_playback_enter,
    .exit = page_playback_exit,
    .on_created = NULL,
    .on_update = NULL,
    .on_roller = page_playback_on_roller,
    .on_click = page_playback_on_click,
    .on_right_button = page_playback_on_right_button,
};
