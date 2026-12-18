// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "osd_file.h"

#ifdef EMULATOR_BUILD
// The simulator has no recorder, so there is never a clip to follow.
void osd_file_note_update(void) {}
void osd_file_start(void) {}
#else

#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <log/log.h>

#include "core/dvr.h"
#include "core/msp_displayport.h"
#include "core/settings.h"
#include "core/telemetry.h"
#include "record/record_definitions.h"
#include "ui/page_common.h"

// Walksnail Avatar .osd layout (see osd_file.h).
#define OF_HEADER_BYTES 40
#define OF_GRID_W       53
#define OF_GRID_H       20
#define OF_X_OFFSET     1 // centre the 50 x 18 HDZero grid in 53 x 20
#define OF_Y_OFFSET     1

#define OF_POLL_MS      20   // how often the writer looks for changes
#define OF_MIN_GAP_MS   50   // at most 20 frames a second
#define OF_KEEPALIVE_MS 1000 // a frame at least once a second, so tools see the length
#define OF_FLUSH_MS     1000
#define OF_MAX_LAG_MS   2000 // largest believable gap between clip start and our open

static atomic_uint osd_generation;

void osd_file_note_update(void) {
    atomic_fetch_add(&osd_generation, 1);
}

static uint64_t mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000u + ts.tv_nsec / 1000000u;
}

static void put_le16(uint8_t *p, uint16_t v) {
    p[0] = v & 0xff;
    p[1] = v >> 8;
}

static void put_le32(uint8_t *p, uint32_t v) {
    p[0] = v & 0xff;
    p[1] = (v >> 8) & 0xff;
    p[2] = (v >> 16) & 0xff;
    p[3] = v >> 24;
}

typedef struct {
    FILE *fp;
    char clip[256];    // clip path this file belongs to ("" when closed)
    char skipped[256]; // clip we gave up on after an error; not retried
    uint64_t t0;       // monotonic ms at the clip's first frame (estimated)
    uint64_t last_write, last_flush;
    unsigned last_generation;
    unsigned frames;
} osd_file_state_t;

// Read the clip the recorder is writing now. Returns false when none.
static bool current_clip(char *out, size_t size, struct stat *st) {
    FILE *f = fopen(NOW_RECORDING_FILE, "r");
    if (!f) return false;
    size_t n = fread(out, 1, size - 1, f);
    bool ok = !ferror(f) && n > 0;
    if (ok && fstat(fileno(f), st) != 0) memset(st, 0, sizeof(*st));
    fclose(f);
    if (!ok) return false;
    out[n] = '\0';
    char *nl = strpbrk(out, "\r\n");
    if (nl) *nl = '\0';
    return out[0] == '/';
}

// hdz_0001.mp4 -> hdz_0001.osd (same folder, same base name).
static bool osd_path_for(const char *clip, char *out, size_t size) {
    const char *dot = strrchr(clip, '.');
    const char *slash = strrchr(clip, '/');
    int base = (dot && (!slash || dot > slash)) ? (int)(dot - clip) : (int)strlen(clip);
    return snprintf(out, size, "%.*s." REC_osdFileTYPE, base, clip) < (int)size;
}

static void close_file(osd_file_state_t *s, const char *why) {
    if (!s->fp) return;
    if (fclose(s->fp) != 0) LOGW("osd file: close failed (%s)", strerror(errno));
    LOGI("osd file: closed %s after %u frames (%s)", s->clip, s->frames, why);
    s->fp = NULL;
    s->clip[0] = '\0';
}

// The recorder names the clip just after its first frame; the name file's
// timestamp tells how long ago that was.
static uint64_t clip_start_lag(const struct stat *st) {
    uint64_t lag = 0;
    struct timespec rt;
    clock_gettime(CLOCK_REALTIME, &rt);
    if (st->st_mtime) {
        int64_t d = ((int64_t)rt.tv_sec - (int64_t)st->st_mtime) * 1000 +
                    ((int64_t)rt.tv_nsec - (int64_t)st->st_mtim.tv_nsec) / 1000000;
        if (d > 0) lag = d > OF_MAX_LAG_MS ? OF_MAX_LAG_MS : (uint64_t)d;
    }
    return lag;
}

static bool write_frame(osd_file_state_t *s, uint64_t now) {
    static uint8_t frame[4 + OF_GRID_W * OF_GRID_H * 2];
    uint32_t ms = now > s->t0 ? (uint32_t)(now - s->t0) : 0;
    put_le32(frame, ms);
    uint8_t *grid = frame + 4;
    for (int y = 0; y < OF_GRID_H; y++) {
        for (int x = 0; x < OF_GRID_W; x++) {
            int r = y - OF_Y_OFFSET, c = x - OF_X_OFFSET;
            uint16_t ch = 0x20;
            if (r >= 0 && r < HD_VMAX && c >= 0 && c < HD_HMAX) ch = fc_osd[r][c] & 0x3ff;
            put_le16(grid + (y * OF_GRID_W + x) * 2, ch);
        }
    }
    if (fwrite(frame, sizeof(frame), 1, s->fp) != 1) return false;
    s->frames++;
    s->last_write = now;
    return true;
}

static bool open_file(osd_file_state_t *s, const char *clip, const struct stat *st, uint64_t now) {
    char path[sizeof(s->clip) + 8];
    if (!osd_path_for(clip, path, sizeof(path))) return false;
    s->fp = fopen(path, "wb");
    if (!s->fp) {
        LOGW("osd file: cannot create %s (%s)", path, strerror(errno));
        return false;
    }
    snprintf(s->clip, sizeof(s->clip), "%s", clip);

    uint64_t lag = clip_start_lag(st);
    s->t0 = now - lag;

    uint8_t header[OF_HEADER_BYTES] = {0};
    memcpy(header, fc_variant, 4);
    s->frames = 0;
    if (fwrite(header, sizeof(header), 1, s->fp) != 1 || !write_frame(s, now)) {
        LOGW("osd file: write failed for %s", path);
        return false;
    }
    s->last_flush = now;
    LOGI("osd file: recording %s (fc %.4s, start lag %u ms)", path, fc_variant, (unsigned)lag);
    return true;
}

// ---- Telemetry subtitles: <clip>.srt, one entry a second while the radio's
// telemetry is fresh (see core/telemetry.c). Created on the first entry, so
// clips without telemetry get no file.
typedef struct {
    FILE *fp;
    char clip[256];
    bool failed;
    uint64_t t0;
    long last_slot;
    unsigned index;
} srt_state_t;

static void srt_close(srt_state_t *t) {
    if (t->fp) {
        fclose(t->fp);
        LOGI("srt: closed %s after %u entries", t->clip, t->index);
    }
    t->fp = NULL;
    t->clip[0] = '\0';
}

static void srt_time(char *out, size_t size, long ms) {
    snprintf(out, size, "%02ld:%02ld:%02ld,%03ld", ms / 3600000, ms / 60000 % 60, ms / 1000 % 60, ms % 1000);
}

static void srt_step(srt_state_t *t, const char *clip, const struct stat *st, uint64_t now) {
    if (!clip) {
        srt_close(t);
        return;
    }
    if (strcmp(clip, t->clip) != 0) {
        srt_close(t);
        snprintf(t->clip, sizeof(t->clip), "%s", clip);
        t->failed = false;
        t->t0 = now - clip_start_lag(st);
        t->last_slot = -1;
        t->index = 0;
    }
    if (t->failed)
        return;
    long slot = (long)((now - t->t0) / 1000);
    if (slot <= t->last_slot)
        return;
    t->last_slot = slot;

    char text[192];
    if (!telemetry_summary(text, sizeof(text)))
        return;
    if (!t->fp) {
        char path[sizeof(t->clip) + 8];
        const char *dot = strrchr(t->clip, '.');
        int base = dot ? (int)(dot - t->clip) : (int)strlen(t->clip);
        snprintf(path, sizeof(path), "%.*s." REC_srtFileTYPE, base, t->clip);
        t->fp = fopen(path, "w");
        if (!t->fp) {
            LOGW("srt: cannot create %s (%s)", path, strerror(errno));
            t->failed = true;
            return;
        }
        LOGI("srt: telemetry subtitles in %s", path);
    }
    char from[16], to[16];
    srt_time(from, sizeof(from), slot * 1000);
    srt_time(to, sizeof(to), slot * 1000 + 1000);
    if (fprintf(t->fp, "%u\n%s --> %s\n%s\n\n", ++t->index, from, to, text) < 0 || fflush(t->fp) != 0) {
        LOGW("srt: write failed for %s, giving up on this clip", t->clip);
        fclose(t->fp);
        t->fp = NULL;
        t->failed = true;
    }
}

static void *osd_file_thread(void *unused) {
    (void)unused;
    osd_file_state_t s = {0};
    srt_state_t srt = {0};
    for (;;) {
        usleep(OF_POLL_MS * 1000);
        uint64_t now = mono_ms();
        char clip[sizeof(s.clip)];
        struct stat st;
        bool have_clip = dvr_is_recording && g_sdcard_ready && current_clip(clip, sizeof(clip), &st);
        srt_step(&srt, have_clip ? clip : NULL, &st, now);

        bool wanted = have_clip && g_setting.record.osd_file && g_source_info.source == SOURCE_HDZERO;
        if (!wanted) {
            close_file(&s, "recording stopped");
            s.skipped[0] = '\0';
            continue;
        }
        if (s.fp && strcmp(clip, s.clip) != 0) close_file(&s, "next clip");
        if (!s.fp) {
            if (strcmp(clip, s.skipped) == 0) continue;
            if (!open_file(&s, clip, &st, now)) {
                close_file(&s, "error");
                snprintf(s.skipped, sizeof(s.skipped), "%s", clip);
                continue;
            }
            s.last_generation = atomic_load(&osd_generation);
            continue;
        }
        unsigned generation = atomic_load(&osd_generation);
        uint64_t gap = now - s.last_write;
        if ((generation != s.last_generation && gap >= OF_MIN_GAP_MS) || gap >= OF_KEEPALIVE_MS) {
            s.last_generation = generation;
            if (!write_frame(&s, now)) {
                LOGW("osd file: write failed for %s, giving up on this clip", s.clip);
                snprintf(s.skipped, sizeof(s.skipped), "%s", s.clip);
                close_file(&s, "error");
                continue;
            }
        }
        if (now - s.last_flush >= OF_FLUSH_MS) {
            fflush(s.fp);
            s.last_flush = now;
        }
    }
    return NULL;
}

void osd_file_start(void) {
    pthread_t thread;
    if (pthread_create(&thread, NULL, osd_file_thread, NULL) != 0) {
        LOGE("osd file: thread start failed");
        return;
    }
    pthread_detach(thread);
}

#endif // EMULATOR_BUILD
