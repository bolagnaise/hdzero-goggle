#include "ui/ui_statusbar.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include <log/log.h>

#include "../conf/ui.h"

#include "core/battery.h"
#include "core/common.hh"
#include "core/osd.h"
#include "core/scan_core.h"
#include "core/settings.h"
#include "driver/beep.h"
#include "lang/language.h"
#include "ui/page_common.h"
#include "ui/page_playback.h"
#include "ui/page_storage.h"
#include "ui/page_wifi.h"
#include "ui/ui_porting.h"
#include "ui/ui_style.h"
#include "ui/ui_theme.h"
#include "util/sdcard.h"

///////////////////////////////////////////////////////////////////////////////
// local
enum STATUS_GOGGLE {
    STS_GOGGLE_SDCARD,
    STS_GOGGLE_SOURCE,
    STS_GOGGLE_ELRS,
    STS_GOGGLE_WIFI,
    STS_GOGGLE_BATT,
    STS_GOGGLE_TOTAL
};

enum STATUS_BOXLITE {
    STS_BOXLITE_SDCARD,
    STS_BOXLITE_SOURCE,
    STS_BOXLITE_BATT,
    STS_BOXLITE_TOTAL
};

#define STS_SDCARD (g_setting.has_all_features ? STS_GOGGLE_SDCARD : STS_BOXLITE_SDCARD)
#define STS_SOURCE (g_setting.has_all_features ? STS_GOGGLE_SOURCE : STS_BOXLITE_SOURCE)
#define STS_ELRS   (STS_GOGGLE_ELRS)
#define STS_WIFI   (STS_GOGGLE_WIFI)
#define STS_BATT   (g_setting.has_all_features ? STS_GOGGLE_BATT : STS_BOXLITE_BATT)
#define STS_TOTAL  (g_setting.has_all_features ? STS_GOGGLE_TOTAL : STS_BOXLITE_TOTAL)

static lv_obj_t *label[STS_GOGGLE_TOTAL];
static lv_obj_t *img_sdc;
static lv_obj_t *img_battery;
static bool source_detecting = false;

// Formats the "RF: ..." source text for the current source/channel. Shared by
// statusbar_init, statubar_update, and statusbar_source_detecting(false).
static void statusbar_format_source(char *buf, size_t len) {
    if (g_source_info.source == SOURCE_HDZERO) {
#if defined(HDZBOXPRO) || defined(HDZGOGGLE2)
        if (g_setting.source.auto_protocol_detect) {
            snprintf(buf, len, "%s: %s", _lang("RF"),
                     channel2str_tagged(PROTOCOL_HDZ,
                                        g_setting.scan.channel & 0x7F));
        } else
#endif
        {
            snprintf(buf, len, "%s: HDZero %s", _lang("RF"),
                     channel2str(1, g_setting.source.hdzero_band,
                                 g_setting.scan.channel & 0x7F));
        }
    } else if (g_source_info.source == SOURCE_HDMI_IN) {
        snprintf(buf, len, "HDMI %s", _lang("In"));
    } else if (g_source_info.source == SOURCE_AV_IN) {
        snprintf(buf, len, "AV %s", _lang("In"));
    } else if (g_source_info.source == SOURCE_AV_MODULE) {
#if defined(HDZGOGGLE)
        snprintf(buf, len, "%s: %s", _lang("RF"), _lang("Analog"));
#else // BoxPro + G2: built-in analog, with channel and auto-detect tagging
        if (g_setting.source.auto_protocol_detect) {
            snprintf(buf, len, "%s: %s", _lang("RF"),
                     channel2str_tagged(PROTOCOL_ANALOG,
                                        g_setting.source.analog_channel));
        } else {
            snprintf(buf, len, "%s: %s %s", _lang("RF"), _lang("Analog"),
                     channel2str(0, 0, g_setting.source.analog_channel));
        }
#endif
    } else {
        snprintf(buf, len, " ");
    }
}

// Swap the status bar's RF source tag for "RF: Detecting..." while the
// blocking Auto Detect source entry probes (5-10s); restore it afterwards.
void statusbar_source_detecting(bool on) {
    char buf[128];

    source_detecting = on;
    if (on)
        snprintf(buf, sizeof(buf), "%s: %s...", _lang("RF"), _lang("Detecting"));
    else
        statusbar_format_source(buf, sizeof(buf));
    lv_label_set_text(label[STS_SOURCE], buf);
}

LV_IMG_DECLARE(img_bat);
LV_IMG_DECLARE(img_esp);
LV_IMG_DECLARE(img_ic);
LV_IMG_DECLARE(img_logo);
LV_IMG_DECLARE(img_logo_rebels);
LV_IMG_DECLARE(img_lowBattery);
LV_IMG_DECLARE(img_sdcard);
LV_IMG_DECLARE(img_noSdcard);
LV_IMG_DECLARE(img_wifi);

static lv_obj_t *img_logo_obj = NULL;

// The stock status bar icons are solid images painted on the HDZero bar
// colour (#131313). On any other bar colour that shows as a grey box, so make
// a copy of each icon with that background turned transparent.
#define BAR_ICON_KEY_R 0x13
#define BAR_ICON_KEY_G 0x13
#define BAR_ICON_KEY_B 0x13
#define BAR_ICON_KEY_TOL 2
#define BAR_ICON_CACHE 12

static const lv_img_dsc_t *bar_icon(const lv_img_dsc_t *src) {
#if LV_COLOR_DEPTH == 32
    static struct {
        const lv_img_dsc_t *src;
        lv_img_dsc_t dsc;
    } cache[BAR_ICON_CACHE];

    if (!src || src->header.cf != LV_IMG_CF_TRUE_COLOR)
        return src;
    for (int i = 0; i < BAR_ICON_CACHE; i++) {
        if (cache[i].src == src)
            return &cache[i].dsc;
    }
    for (int i = 0; i < BAR_ICON_CACHE; i++) {
        if (cache[i].src)
            continue;
        const size_t n = (size_t)src->header.w * src->header.h;
        if (src->data_size < n * 4)
            return src;
        uint8_t *buf = malloc(n * 4);
        if (!buf)
            return src;
        memcpy(buf, src->data, n * 4);
        for (size_t k = 0; k < n; k++) {
            uint8_t *px = buf + k * 4; // B, G, R, A
            if (abs(px[0] - BAR_ICON_KEY_B) <= BAR_ICON_KEY_TOL &&
                abs(px[1] - BAR_ICON_KEY_G) <= BAR_ICON_KEY_TOL &&
                abs(px[2] - BAR_ICON_KEY_R) <= BAR_ICON_KEY_TOL)
                px[3] = 0;
            else
                px[3] = 0xFF;
        }
        cache[i].dsc = *src;
        cache[i].dsc.header.cf = LV_IMG_CF_TRUE_COLOR_ALPHA;
        cache[i].dsc.data_size = n * 4;
        cache[i].dsc.data = buf;
        cache[i].src = src;
        return &cache[i].dsc;
    }
#endif
    return src;
}

#ifdef EMULATOR_BUILD
#define LOGO_SDCARD_FILE "A:logo.png"
#else
#define LOGO_SDCARD_FILE "A:/mnt/extsd/logo.png"
#endif
#define LOGO_SDCARD_MAX_BYTES (512 * 1024)
#define LOGO_SDCARD_MAX_DIM   1024

// SD card logo, decoded once and scaled down to fit the logo box, so the
// status bar redraws from memory and never touches the card or the decoder.
static lv_img_dsc_t sd_logo_dsc;
static uint8_t *sd_logo_buf = NULL;

static void sd_logo_free(void) {
    free(sd_logo_buf);
    sd_logo_buf = NULL;
    memset(&sd_logo_dsc, 0, sizeof(sd_logo_dsc));
}

static bool sd_logo_load(lv_coord_t box_w, lv_coord_t box_h) {
    sd_logo_free();

    struct stat st;
    if (stat(LOGO_SDCARD_FILE + 2, &st) != 0)
        return false;
    if (st.st_size <= 0 || st.st_size > LOGO_SDCARD_MAX_BYTES) {
        LOGW("custom logo %s is %ld bytes, limit is %d", LOGO_SDCARD_FILE, (long)st.st_size, LOGO_SDCARD_MAX_BYTES);
        return false;
    }

    lv_img_header_t header;
    if (lv_img_decoder_get_info(LOGO_SDCARD_FILE, &header) != LV_RES_OK || header.w == 0 || header.h == 0 ||
        header.w > LOGO_SDCARD_MAX_DIM || header.h > LOGO_SDCARD_MAX_DIM) {
        LOGW("custom logo %s unreadable or larger than %dx%d", LOGO_SDCARD_FILE, LOGO_SDCARD_MAX_DIM, LOGO_SDCARD_MAX_DIM);
        return false;
    }

    lv_img_decoder_dsc_t dec;
    if (lv_img_decoder_open(&dec, LOGO_SDCARD_FILE, lv_color_black(), 0) != LV_RES_OK)
        return false;
    if (!dec.img_data || dec.header.cf != LV_IMG_CF_TRUE_COLOR_ALPHA) {
        lv_img_decoder_close(&dec);
        return false;
    }

    // scale up or down to fill the box, keeping the aspect ratio
    const int sw = dec.header.w, sh = dec.header.h;
    int dw, dh;
    if ((long)sw * box_h > (long)sh * box_w) {
        dw = box_w;
        dh = (int)((long)sh * box_w / sw);
    } else {
        dh = box_h;
        dw = (int)((long)sw * box_h / sh);
    }
    if (dw < 1)
        dw = 1;
    if (dh < 1)
        dh = 1;

    const int px = LV_IMG_PX_SIZE_ALPHA_BYTE;
    sd_logo_buf = malloc((size_t)dw * dh * px);
    if (!sd_logo_buf) {
        lv_img_decoder_close(&dec);
        return false;
    }

    // box filter: average every source pixel that falls into each target pixel
    for (int y = 0; y < dh; y++) {
        int y0 = y * sh / dh, y1 = (y + 1) * sh / dh;
        if (y1 <= y0)
            y1 = y0 + 1;
        for (int x = 0; x < dw; x++) {
            int x0 = x * sw / dw, x1 = (x + 1) * sw / dw;
            if (x1 <= x0)
                x1 = x0 + 1;
            uint32_t acc[8] = {0};
            uint32_t n = 0;
            for (int yy = y0; yy < y1; yy++) {
                const uint8_t *row = dec.img_data + ((size_t)yy * sw + x0) * px;
                for (int xx = x0; xx < x1; xx++, row += px, n++)
                    for (int c = 0; c < px; c++)
                        acc[c] += row[c];
            }
            uint8_t *out = sd_logo_buf + ((size_t)y * dw + x) * px;
            for (int c = 0; c < px; c++)
                out[c] = (uint8_t)(acc[c] / n);
        }
    }
    lv_img_decoder_close(&dec);

    sd_logo_dsc.header.cf = LV_IMG_CF_TRUE_COLOR_ALPHA;
    sd_logo_dsc.header.w = dw;
    sd_logo_dsc.header.h = dh;
    sd_logo_dsc.data_size = (uint32_t)dw * dh * px;
    sd_logo_dsc.data = sd_logo_buf;
    return true;
}

// Shows the logo picked in Settings > Theme in the top-left of the status bar.
// Called at boot, when the Theme page opens or changes, and when the SD card
// mounts. If the SD card logo is missing or unusable, the FPV Rebels logo is shown.
void statusbar_update_logo(void) {
    if (!img_logo_obj)
        return;

    const lv_coord_t box_w = img_logo.header.w;
    const lv_coord_t box_h = img_logo.header.h;
    const lv_img_dsc_t *src = &img_logo_rebels;

    if (g_setting.logo.mode == SETTING_LOGO_HDZERO) {
        src = &img_logo;
    } else if (g_setting.logo.mode == SETTING_LOGO_SDCARD) {
        // detach before freeing the old buffer
        lv_img_set_src(img_logo_obj, &img_logo_rebels);
        if (sd_logo_load(box_w, box_h))
            src = &sd_logo_dsc;
        else
            LOGW("custom logo %s not used, showing FPV Rebels logo", LOGO_SDCARD_FILE);
    }

    if (src != &sd_logo_dsc)
        src = bar_icon(src);
    lv_img_set_src(img_logo_obj, src);
    if (src != &sd_logo_dsc)
        sd_logo_free();
    lv_obj_set_size(img_logo_obj, src->header.w, src->header.h);
}

int statusbar_init(void) {
    char buf[128];

    lv_coord_t *col_dsc = UI_STATUS_BAR_COLS();
    lv_coord_t *row_dsc = UI_STATUS_BAR_ROWS();

    /*Create a container with grid*/
    lv_obj_t *cont = lv_obj_create(lv_scr_act());
    lv_obj_set_size(cont, DRAW_HOR_RES_FHD, img_logo.header.h);
    lv_obj_set_pos(cont, 0, 0);
    lv_obj_set_layout(cont, LV_LAYOUT_GRID);
    lv_obj_clear_flag(cont, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_set_style_bg_color(cont, theme_bar_bg(), 0);
    lv_obj_set_style_border_width(cont, 0, 0);
    if (!theme_is_stock()) {
        // brand stripe along the bottom of the status bar
        lv_obj_set_style_border_side(cont, LV_BORDER_SIDE_BOTTOM, 0);
        lv_obj_set_style_border_color(cont, theme_primary(), 0);
        lv_obj_set_style_border_width(cont, 3, 0);
    }
    lv_obj_set_style_radius(cont, 0, 0);
    lv_obj_set_style_pad_row(cont, 0, 0);
    lv_obj_set_style_pad_column(cont, 0, 0);

    lv_obj_set_style_grid_column_dsc_array(cont, col_dsc, 0);
    lv_obj_set_style_grid_row_dsc_array(cont, row_dsc, 0);

    img_logo_obj = lv_img_create(cont);
    lv_obj_set_grid_cell(img_logo_obj, LV_GRID_ALIGN_CENTER, 0, 1,
                         LV_GRID_ALIGN_CENTER, 0, 1);
    statusbar_update_logo();

    img_sdc = lv_img_create(cont);
    lv_img_set_src(img_sdc, bar_icon(&img_sdcard));
    lv_obj_set_size(img_sdc, img_sdcard.header.w, img_sdcard.header.h);
    lv_obj_set_grid_cell(img_sdc, LV_GRID_ALIGN_CENTER, 1, 1,
                         LV_GRID_ALIGN_CENTER, 0, 1);

    lv_obj_t *img2 = lv_img_create(cont);
    lv_img_set_src(img2, bar_icon(&img_ic));
    lv_obj_set_size(img2, img_ic.header.w, img_ic.header.h);
    lv_obj_set_grid_cell(img2, LV_GRID_ALIGN_CENTER, 3, 1,
                         LV_GRID_ALIGN_CENTER, 0, 1);

    if (g_setting.has_all_features) {
        lv_obj_t *img3 = lv_img_create(cont);
        lv_img_set_src(img3, bar_icon(&img_esp));
        lv_obj_set_size(img3, img_esp.header.w, img_esp.header.h);
        lv_obj_set_grid_cell(img3, LV_GRID_ALIGN_CENTER, 5, 1,
                             LV_GRID_ALIGN_CENTER, 0, 1);

        lv_obj_t *img4 = lv_img_create(cont);
        lv_img_set_src(img4, bar_icon(&img_wifi));
        lv_obj_set_size(img4, img_wifi.header.w, img_wifi.header.h);
        lv_obj_set_grid_cell(img4, LV_GRID_ALIGN_CENTER, 7, 1,
                             LV_GRID_ALIGN_CENTER, 0, 1);
    }

    img_battery = lv_img_create(cont);
    lv_img_set_src(img_battery, bar_icon(&img_bat));
    lv_obj_set_size(img_battery, img_bat.header.w, img_bat.header.h);
    lv_obj_set_grid_cell(img_battery, LV_GRID_ALIGN_CENTER, (g_setting.has_all_features ? 9 : 5), 1, LV_GRID_ALIGN_CENTER, 0, 1);

    for (int i = 0; i < STS_TOTAL; ++i) {
        label[i] = lv_label_create(cont);
        lv_obj_set_width(label[i], UI_STATUS_BAR_LABEL_WIDTH()); /*Set smaller width to make the lines wrap*/
        lv_obj_set_style_text_align(label[i], LV_TEXT_ALIGN_LEFT, 0);
        lv_obj_set_style_text_color(label[i], lv_color_hex(TEXT_COLOR_DEFAULT), 0);
        lv_obj_set_style_text_font(label[i], UI_MENU_ENTRY_FONT, 0);

        if (i == STS_SDCARD) {
            lv_label_set_long_mode(label[i], LV_LABEL_LONG_SCROLL_CIRCULAR);
        } else {
            lv_label_set_long_mode(label[i], LV_LABEL_LONG_DOT); /*Break the long lines*/
        }

        lv_obj_set_grid_cell(label[i], LV_GRID_ALIGN_CENTER, ((i + 1) * 2), 1, LV_GRID_ALIGN_CENTER, 0, 1);
    }

    snprintf(buf, sizeof(buf), "%s", _lang("Detecting"));

    lv_label_set_text(label[STS_SDCARD], buf);
    lv_label_set_recolor(label[STS_SDCARD], true);

    statusbar_format_source(buf, sizeof(buf));
    lv_label_set_text(label[STS_SOURCE], buf);

    if (g_setting.has_all_features) {
        snprintf(buf, sizeof(buf), "ELRS: %s", _lang("Off"));
        lv_label_set_text(label[STS_ELRS], buf);

        snprintf(buf, sizeof(buf), "WiFi: %s", _lang("Off"));
        lv_label_set_text(label[STS_WIFI], buf);
    }

    lv_label_set_text(label[STS_BATT], "       ");
    return 0;
}

void statubar_update(void) {
    char buf[128];
    memset(buf, 0, sizeof(buf));

    // display battery voltage
    battery_get_voltage_str(buf);
    lv_label_set_text(label[STS_BATT], buf);

    {
#define BEEP_INTERVAL 20
#define BEEP_INTERVAL_RAPID 10
#define GRADUAL_SLOW_BEEP_MS 20000
#define GRADUAL_SLOW_CONFIRM_MS 3000
#define GRADUAL_RAPID_BEEP_MS 1000
#define GRADUAL_BLINK_MS 400
        static uint8_t beep_gap = 0;

        const bool low = battery_is_low();
        if (low)
            lv_img_set_src(img_battery, bar_icon(&img_lowBattery));
        else
            lv_img_set_src(img_battery, bar_icon(&img_bat));
        // default both the icon and the voltage text to visible; the gradual
        // rapid/critical stages hide them on alternate phases to blink them
        lv_obj_clear_flag(img_battery, LV_OBJ_FLAG_HIDDEN);
        lv_obj_clear_flag(label[STS_BATT], LV_OBJ_FLAG_HIDDEN);

        switch (g_setting.power.warning_type) {
        case SETTING_POWER_WARNING_TYPE_BEEP:
            if (low) {
                if (beep_gap++ == BEEP_INTERVAL) {
                    beep();
                    beep_gap = 0;
                }
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_hex(TEXT_COLOR_DEFAULT), 0);
            }
            break;

        case SETTING_POWER_WARNING_TYPE_VISUAL:
            if (low)
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(255, 0, 0), 0);
            else
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_hex(TEXT_COLOR_DEFAULT), 0);
            break;

        case SETTING_POWER_WARNING_TYPE_BOTH:
            if (low) {
                if (beep_gap++ == BEEP_INTERVAL) {
                    beep();
                    beep_gap = 0;
                }
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(255, 0, 0), 0);
            } else
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_hex(TEXT_COLOR_DEFAULT), 0);
            break;
        case SETTING_POWER_WARNING_TYPE_GRADUAL: {
            const battery_warn_level_t lvl = battery_warn_level();
            const bool blink_off = (lv_tick_get() / GRADUAL_BLINK_MS) % 2;

            // icon: low-battery from the slow stage onward, normal otherwise
            if (lvl >= BATTERY_WARN_SLOW)
                lv_img_set_src(img_battery, bar_icon(&img_lowBattery));
            else
                lv_img_set_src(img_battery, bar_icon(&img_bat));

            // blink the icon at the rapid and critical stages (it was made
            // visible before the switch; hide it on alternate phases)
            if (lvl >= BATTERY_WARN_RAPID && blink_off)
                lv_obj_add_flag(img_battery, LV_OBJ_FLAG_HIDDEN);

            // text color: amber (subtle) -> orange (slow) -> red (rapid) ->
            // dark red (critical, below the warning voltage)
            if (lvl == BATTERY_WARN_SUBTLE)
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(255, 191, 0), 0); // amber
            else if (lvl == BATTERY_WARN_SLOW)
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(255, 128, 0), 0); // orange
            else if (lvl == BATTERY_WARN_RAPID)
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(255, 0, 0), 0); // red
            else if (lvl == BATTERY_WARN_CRITICAL)
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_make(220, 0, 0), 0); // dark red
            else
                lv_obj_set_style_text_color(label[STS_BATT], lv_color_hex(TEXT_COLOR_DEFAULT), 0);

            // critical also blinks the voltage text, in sync with the icon
            if (lvl == BATTERY_WARN_CRITICAL && blink_off)
                lv_obj_add_flag(label[STS_BATT], LV_OBJ_FLAG_HIDDEN);

            // beep cadence per stage:
            //   slow     - one short beep every 20 s
            //   rapid    - one beep every 1 s
            //   critical - fast tick cadence (below the warning voltage)
            // The voltage is sampled ~2 Hz unsmoothed, so it jitters across the
            // subtle/slow boundary; require the level to hold at slow+ for
            // GRADUAL_SLOW_CONFIRM_MS before the slow beep so brief dips don't
            // beep while effectively in the subtle stage. Wall-clock timing
            // (lv_tick_get) keeps the slow/rapid cadences independent of loop rate.
            static uint32_t warn_since = 0;     // tick the level first reached slow+
            static uint32_t last_slow_beep = 0;
            static uint32_t last_rapid_beep = 0;
            uint32_t now = lv_tick_get();
            if (lvl >= BATTERY_WARN_SLOW) {
                if (warn_since == 0)
                    warn_since = now;
            } else {
                warn_since = 0;
            }

            if (lvl == BATTERY_WARN_SLOW) {
                if (warn_since && (now - warn_since) >= GRADUAL_SLOW_CONFIRM_MS &&
                    (now - last_slow_beep) >= GRADUAL_SLOW_BEEP_MS) {
                    beep();
                    last_slow_beep = now;
                }
            } else if (lvl == BATTERY_WARN_RAPID) {
                if (now - last_rapid_beep >= GRADUAL_RAPID_BEEP_MS) {
                    beep();
                    last_rapid_beep = now;
                }
            } else if (lvl == BATTERY_WARN_CRITICAL) {
                if (beep_gap++ >= BEEP_INTERVAL_RAPID) {
                    beep();
                    beep_gap = 0;
                }
            }
            break;
        }
        default:
            break;
        }
    }

    static int hdzero_channel_last = 0;
    static int analog_channel_last = 0;
    static source_t source_last = SOURCE_HDZERO;
    static setting_sources_hdzero_band_t hdzero_band_last = SETTING_SOURCES_HDZERO_BAND_RACEBAND;
    static bool auto_protocol_detect_last = false;
    uint8_t channel_changed = (hdzero_channel_last != g_setting.scan.channel) || (analog_channel_last != g_setting.source.analog_channel);
    if (!source_detecting &&
        (channel_changed || (source_last != g_source_info.source) ||
         (hdzero_band_last != g_setting.source.hdzero_band) ||
         (auto_protocol_detect_last != g_setting.source.auto_protocol_detect))) {
        memset(buf, 0, sizeof(buf));
        statusbar_format_source(buf, sizeof(buf));
        lv_label_set_text(label[STS_SOURCE], buf);
    }

    hdzero_channel_last = g_setting.scan.channel;
    analog_channel_last = g_setting.source.analog_channel;
    source_last = g_source_info.source;
    hdzero_band_last = g_setting.source.hdzero_band;
    auto_protocol_detect_last = g_setting.source.auto_protocol_detect;

    if (page_storage_is_sd_repair_active()) {
        lv_img_set_src(img_sdc, bar_icon(&img_sdcard));
        lv_label_set_text(label[STS_SDCARD], _lang("Integrity check"));
    } else if (-1 == g_bootup_sdcard_state) {
        static bool sd_logo_card_last = false;
        if (g_sdcard_enable != sd_logo_card_last) {
            sd_logo_card_last = g_sdcard_enable;
            if (g_setting.logo.mode == SETTING_LOGO_SDCARD)
                statusbar_update_logo(); // card mounted or removed after boot
        }
        if (g_sdcard_enable) {
            int cnt = get_videofile_cnt();
            float gb = sdcard_free_size() / 1024.0;
            lv_img_set_src(img_sdc, bar_icon(&img_sdcard));
            if (cnt != 0) {
                if (sdcard_is_full())
                    snprintf(buf, sizeof(buf), "%d %s, %s %s", cnt, _lang("clip(s)"), _lang("SD Card"), _lang("full"));
                else
                    snprintf(buf, sizeof(buf), "%d %s, %.2fGB %s", cnt, _lang("clip(s)"), gb, _lang("available"));
            } else {
                if (sdcard_is_full())
                    snprintf(buf, sizeof(buf), "#FF0000 %s %s#", _lang("SD Card"), _lang("full"));
                else
                    snprintf(buf, sizeof(buf), "%.2fGB %s", gb, _lang("available"));
            }
        } else {
            lv_img_set_src(img_sdc, bar_icon(&img_noSdcard));

            if (sdcard_inserted()) {
                strcpy(buf, _lang("Unsupported"));
            } else {
                strcpy(buf, _lang("No SD Card"));
            }
        }

        lv_label_set_text(label[STS_SDCARD], buf);
    }

    if (g_setting.has_all_features) {
        if (g_setting.elrs.enable) {
            snprintf(buf, sizeof(buf), "ELRS: %s ", _lang("On"));
            lv_label_set_text(label[STS_ELRS], buf);
        } else {
            snprintf(buf, sizeof(buf), "ELRS: %s ", _lang("Off"));
            lv_label_set_text(label[STS_ELRS], buf);
        }

        page_wifi_get_statusbar_text(buf, sizeof(buf));
        lv_label_set_text(label[STS_WIFI], buf);
    }
}
