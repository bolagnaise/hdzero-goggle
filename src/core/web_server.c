// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
//
// Phone web app over Wi-Fi: see web_server.h for the routes.
// Clips can be over 2 GB on exFAT cards, so use 64-bit file offsets here.
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include "web_server.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#if !defined(_WIN32)
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#if defined(__linux__)
#include <sys/sendfile.h>
#endif
#endif

#include <log/log.h>
#include <minIni.h>

#include "core/common.hh"
#include "core/dvr.h"
#include "core/osd.h"
#include "core/osd_font.h"
#include "core/osd_layout.h"
#include "core/msp_displayport.h"
#include "core/settings.h"
#include "core/web_settings.h"
#include "platform/paths.h"
#include "record/record_definitions.h"
#include "ui/page_common.h"
#include "ui/ui_statusbar.h"
#include "ui/ui_theme.h"
#include "util/sdcard.h"

#if defined(_WIN32)
// The Windows emulator has no BSD sockets; the web app is device-only there.
void web_server_start(void) {}
const char *web_server_pin(void) { return ""; }
#else

#ifdef EMULATOR_BUILD
#define WEB_PORT 8080
#else
#define WEB_PORT 80
#endif

#define WEB_MAX_CLIENTS 6       // concurrent connections (a phone opens 2-4)
#define WEB_REQ_MAX 4096        // request line + headers
#define WEB_BODY_MAX 2048       // POST bodies are tiny key=value forms
#define WEB_IO_TIMEOUT_S 20     // drop stalled phones instead of holding a thread
#define WEB_RECORDING_AGE_S 20  // a clip written to this recently is still recording
#define WEB_HLS_FIRST_S 1       // length of the first HLS segment (time to first frame)
#define WEB_HLS_SEGMENT_S 2     // length of the other HLS segments
#define WEB_NAME_MAX 128
#define TS_PACKET 188
#define WEB_PIN_LEN 6
#define WEB_TOKEN_HEX 32           // 128-bit session cookie
#define WEB_LOGIN_MAX_FAILS 5      // wrong PINs in a row before a lockout
#define WEB_LOGIN_LOCK_S 60
#define WEB_RECORDING_RATE (2 << 20) // bytes/s for all transfers while recording
#define WEB_COOKIE "hdz_auth"
#define WEB_LOGO_MAX (512 * 1024) // same limit as the status bar loader
#define WEB_FONT_MAX (8 << 20)    // same limit as the OSD font loader

#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0 // macOS: SO_NOSIGPIPE is set on each socket instead
#endif

static atomic_int web_clients = 0;
static __thread bool head_only; // HEAD request: headers, no body

/* ------------------------------------------------------------------ */
/* PIN and session cookie                                              */
/* ------------------------------------------------------------------ */

static pthread_once_t cred_once = PTHREAD_ONCE_INIT;
static char web_pin[WEB_PIN_LEN + 1];
static char web_token[WEB_TOKEN_HEX + 1];
static pthread_mutex_t login_lock = PTHREAD_MUTEX_INITIALIZER;
static int login_fails = 0;
static time_t login_locked_until = 0;

static void random_bytes(uint8_t *out, size_t n) {
    size_t got = 0;
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd >= 0) {
        while (got < n) {
            ssize_t r = read(fd, out + got, n - got);
            if (r <= 0)
                break;
            got += (size_t)r;
        }
        close(fd);
    }
    if (got < n) {
        srand((unsigned)time(NULL) ^ (unsigned)getpid());
        for (; got < n; got++)
            out[got] = (uint8_t)rand();
    }
}

static bool all_chars(const char *s, size_t len, const char *allowed) {
    return strlen(s) == len && strspn(s, allowed) == len;
}

static void load_credentials(void) {
    ini_gets("web", "pin", "", web_pin, sizeof(web_pin), SETTING_INI);
    ini_gets("web", "token", "", web_token, sizeof(web_token), SETTING_INI);
    if (!all_chars(web_pin, WEB_PIN_LEN, "0123456789")) {
        uint8_t r[WEB_PIN_LEN];
        random_bytes(r, sizeof(r));
        for (int i = 0; i < WEB_PIN_LEN; i++)
            web_pin[i] = (char)('0' + r[i] % 10);
        web_pin[WEB_PIN_LEN] = 0;
        ini_puts("web", "pin", web_pin, SETTING_INI);
        web_token[0] = 0; // a new PIN signs every phone out
    }
    if (!all_chars(web_token, WEB_TOKEN_HEX, "0123456789abcdef")) {
        uint8_t r[WEB_TOKEN_HEX / 2];
        random_bytes(r, sizeof(r));
        for (size_t i = 0; i < sizeof(r); i++)
            snprintf(web_token + 2 * i, 3, "%02x", r[i]);
        ini_puts("web", "token", web_token, SETTING_INI);
    }
}

const char *web_server_pin(void) {
    if (!settings_get_bool("wifi", "web_app", true))
        return "";
    pthread_once(&cred_once, load_credentials);
    return web_pin;
}

// Compare without an early exit, so timing doesn't leak the secret.
static bool secret_equal(const char *a, const char *b, size_t len) {
    if (strlen(a) != len || strlen(b) != len)
        return false;
    unsigned char diff = 0;
    for (size_t i = 0; i < len; i++)
        diff |= (unsigned char)(a[i] ^ b[i]);
    return diff == 0;
}

/* ------------------------------------------------------------------ */
/* Sharing the SD card with the recorder                               */
/* ------------------------------------------------------------------ */

static pthread_mutex_t pace_lock = PTHREAD_MUTEX_INITIALIZER;
static double pace_next = 0;

static double mono_now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + ts.tv_nsec / 1e9;
}

// While recording, keep all transfers together under WEB_RECORDING_RATE
// so the recorder's writes keep the SD card.
static void pace_transfer(size_t bytes) {
    if (!atomic_load(&dvr_is_recording))
        return;
    pthread_mutex_lock(&pace_lock);
    double now = mono_now();
    if (pace_next < now)
        pace_next = now;
    double wait = pace_next - now;
    pace_next += (double)bytes / WEB_RECORDING_RATE;
    pthread_mutex_unlock(&pace_lock);
    if (wait > 0)
        usleep((useconds_t)(wait * 1e6));
}

/* ------------------------------------------------------------------ */
/* Small growable text buffer                                          */
/* ------------------------------------------------------------------ */

typedef struct {
    char *data;
    size_t len;
    size_t cap;
    bool failed;
} buf_t;

static void buf_reserve(buf_t *b, size_t extra) {
    if (b->failed || b->len + extra + 1 <= b->cap)
        return;
    size_t cap = b->cap ? b->cap : 1024;
    while (cap < b->len + extra + 1)
        cap *= 2;
    char *p = realloc(b->data, cap);
    if (!p) {
        b->failed = true;
        return;
    }
    b->data = p;
    b->cap = cap;
}

static void buf_add(buf_t *b, const char *s, size_t n) {
    buf_reserve(b, n);
    if (b->failed)
        return;
    memcpy(b->data + b->len, s, n);
    b->len += n;
    b->data[b->len] = 0;
}

static void buf_puts(buf_t *b, const char *s) { buf_add(b, s, strlen(s)); }

static void buf_printf(buf_t *b, const char *fmt, ...) {
    char tmp[512];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(tmp, sizeof(tmp), fmt, ap);
    va_end(ap);
    if (n < 0)
        return;
    if ((size_t)n < sizeof(tmp)) {
        buf_add(b, tmp, (size_t)n);
        return;
    }
    buf_reserve(b, (size_t)n);
    if (b->failed)
        return;
    va_start(ap, fmt);
    vsnprintf(b->data + b->len, (size_t)n + 1, fmt, ap);
    va_end(ap);
    b->len += (size_t)n;
}

static void buf_json_str(buf_t *b, const char *s) {
    buf_puts(b, "\"");
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            char e[2] = {'\\', (char)c};
            buf_add(b, e, 2);
        } else if (c < 0x20) {
            buf_printf(b, "\\u%04x", c);
        } else {
            buf_add(b, (const char *)&c, 1);
        }
    }
    buf_puts(b, "\"");
}

static void buf_url_enc(buf_t *b, const char *s) {
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~')
            buf_add(b, (const char *)&c, 1);
        else
            buf_printf(b, "%%%02X", c);
    }
}

/* ------------------------------------------------------------------ */
/* Socket helpers                                                      */
/* ------------------------------------------------------------------ */

static bool send_all(int fd, const char *data, size_t len) {
    while (len > 0) {
        ssize_t n = send(fd, data, len, MSG_NOSIGNAL);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            return false;
        }
        data += n;
        len -= (size_t)n;
    }
    return true;
}

static void send_response(int fd, int code, const char *status, const char *type,
                          const char *body, size_t body_len, const char *extra_headers) {
    char head[512];
    int n = snprintf(head, sizeof(head),
                     "HTTP/1.1 %d %s\r\n"
                     "Content-Type: %s\r\n"
                     "Content-Length: %zu\r\n"
                     "Cache-Control: no-store\r\n"
                     "%s"
                     "Connection: close\r\n\r\n",
                     code, status, type, body_len, extra_headers ? extra_headers : "");
    if (send_all(fd, head, (size_t)n) && body_len && !head_only)
        send_all(fd, body, body_len);
}

static void send_json(int fd, const buf_t *b) {
    if (b->failed || !b->data) {
        send_response(fd, 500, "Internal Server Error", "text/plain", "out of memory", 13, NULL);
        return;
    }
    send_response(fd, 200, "OK", "application/json", b->data, b->len, NULL);
}

static void send_error(int fd, int code, const char *status, const char *message) {
    char body[256];
    int n = snprintf(body, sizeof(body), "{\"error\":\"%s\"}", message);
    send_response(fd, code, status, "application/json", body, (size_t)n, NULL);
}

static void send_ok(int fd) {
    send_response(fd, 200, "OK", "application/json", "{\"ok\":true}", 11, NULL);
}

/* ------------------------------------------------------------------ */
/* Paths and names                                                     */
/* ------------------------------------------------------------------ */

static void media_dir(char *out, size_t size) {
    snprintf(out, size, "%s%s", path_extsd(), REC_packPATH);
}

static void web_dir(char *out, size_t size) {
    snprintf(out, size, "%s/web/", path_app());
}

// A file name inside one folder: no separators, no dot files, no "..".
static bool name_is_safe(const char *name) {
    size_t n = strlen(name);
    if (n == 0 || n >= WEB_NAME_MAX || name[0] == '.')
        return false;
    for (const char *p = name; *p; p++) {
        if (*p == '/' || *p == '\\' || (unsigned char)*p < 0x20)
            return false;
    }
    return strstr(name, "..") == NULL;
}

static bool ext_is(const char *name, const char *ext) {
    const char *dot = strrchr(name, '.');
    return dot && strcasecmp(dot + 1, ext) == 0;
}

static bool is_clip(const char *name) {
    return ext_is(name, REC_packTS) || ext_is(name, REC_packMP4);
}

static int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// Decode %XX and '+' in place.
static void url_decode(char *s) {
    char *o = s;
    for (; *s; s++) {
        if (*s == '%' && hex_val(s[1]) >= 0 && hex_val(s[2]) >= 0) {
            *o++ = (char)(hex_val(s[1]) * 16 + hex_val(s[2]));
            s += 2;
        } else if (*s == '+') {
            *o++ = ' ';
        } else {
            *o++ = *s;
        }
    }
    *o = 0;
}

// Find key in an a=1&b=2 string and copy its decoded value.
static bool form_get(const char *form, const char *key, char *out, size_t size) {
    size_t klen = strlen(key);
    const char *p = form;
    while (p && *p) {
        const char *end = strchr(p, '&');
        size_t len = end ? (size_t)(end - p) : strlen(p);
        if (len > klen && strncmp(p, key, klen) == 0 && p[klen] == '=') {
            size_t vlen = len - klen - 1;
            if (vlen >= size)
                vlen = size - 1;
            memcpy(out, p + klen + 1, vlen);
            out[vlen] = 0;
            url_decode(out);
            return true;
        }
        p = end ? end + 1 : NULL;
    }
    return false;
}

static const char *content_type(const char *name) {
    if (ext_is(name, "html")) return "text/html; charset=utf-8";
    if (ext_is(name, "js")) return "text/javascript; charset=utf-8";
    if (ext_is(name, "css")) return "text/css; charset=utf-8";
    if (ext_is(name, "json")) return "application/json";
    if (ext_is(name, "svg")) return "image/svg+xml";
    if (ext_is(name, "png")) return "image/png";
    if (ext_is(name, "jpg") || ext_is(name, "jpeg")) return "image/jpeg";
    if (ext_is(name, "mp4")) return "video/mp4";
    if (ext_is(name, "ts")) return "video/mp2t";
    if (ext_is(name, "txt") || ext_is(name, "srt") || ext_is(name, "log")) return "text/plain; charset=utf-8";
    return "application/octet-stream";
}

// A clip is still being written while the recorder runs and it changed
// in the last few seconds. Those are never renamed, deleted or streamed.
static bool clip_is_recording(const struct stat *st) {
    return atomic_load(&dvr_is_recording) && time(NULL) - st->st_mtime < WEB_RECORDING_AGE_S;
}

/* ------------------------------------------------------------------ */
/* File sending with Range support                                     */
/* ------------------------------------------------------------------ */

static bool send_file_range(int sock, int fd, off_t start, off_t count) {
#if defined(__linux__)
    while (count > 0) {
        const size_t max = atomic_load(&dvr_is_recording) ? (64 << 10) : (1 << 20);
        size_t chunk = count > (off_t)max ? max : (size_t)count;
        pace_transfer(chunk);
        ssize_t n = sendfile(sock, fd, &start, chunk);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        count -= n;
    }
    return true;
#else
    // macOS emulator: plain read/write loop.
    static __thread char block[64 * 1024];
    if (lseek(fd, start, SEEK_SET) < 0)
        return false;
    while (count > 0) {
        size_t want = count > (off_t)sizeof(block) ? sizeof(block) : (size_t)count;
        pace_transfer(want);
        ssize_t n = read(fd, block, want);
        if (n <= 0 || !send_all(sock, block, (size_t)n))
            return false;
        count -= n;
    }
    return true;
#endif
}

// Parse "bytes=a-b", "bytes=a-" or "bytes=-n". False if absent or unusable.
static bool parse_range(const char *range, off_t size, off_t *start, off_t *end) {
    if (!range || strncmp(range, "bytes=", 6) != 0 || size <= 0)
        return false;
    const char *p = range + 6;
    if (strchr(p, ','))
        return false; // multiple ranges: send the whole file
    char *dash = strchr(p, '-');
    if (!dash)
        return false;
    if (dash == p) {
        long long n = atoll(dash + 1);
        if (n <= 0)
            return false;
        *start = n >= size ? 0 : size - n;
        *end = size - 1;
        return true;
    }
    long long a = atoll(p);
    long long b = dash[1] ? atoll(dash + 1) : (long long)size - 1;
    if (a < 0 || a >= size || b < a)
        return false;
    if (b >= size)
        b = size - 1;
    *start = a;
    *end = b;
    return true;
}

static void serve_file(int sock, const char *path, const char *name, const char *range,
                       bool download, bool cacheable) {
    int fd = open(path, O_RDONLY);
    struct stat st;
    if (fd < 0 || fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) {
        if (fd >= 0)
            close(fd);
        send_error(sock, 404, "Not Found", "not found");
        return;
    }

    off_t start = 0, end = st.st_size - 1;
    bool partial = parse_range(range, st.st_size, &start, &end);
    if (range && !partial && st.st_size > 0 && strncmp(range, "bytes=", 6) == 0 && !strchr(range, ',')) {
        char extra[64];
        snprintf(extra, sizeof(extra), "Content-Range: bytes */%lld\r\n", (long long)st.st_size);
        send_response(sock, 416, "Range Not Satisfiable", "text/plain", "", 0, extra);
        close(fd);
        return;
    }
    off_t count = st.st_size > 0 ? end - start + 1 : 0;

    char head[768];
    int n = snprintf(head, sizeof(head),
                     "HTTP/1.1 %s\r\n"
                     "Content-Type: %s\r\n"
                     "Content-Length: %lld\r\n"
                     "Accept-Ranges: bytes\r\n"
                     "Cache-Control: %s\r\n",
                     partial ? "206 Partial Content" : "200 OK", content_type(name),
                     (long long)count, cacheable ? "max-age=86400" : "no-cache");
    if (partial)
        n += snprintf(head + n, sizeof(head) - n, "Content-Range: bytes %lld-%lld/%lld\r\n",
                      (long long)start, (long long)end, (long long)st.st_size);
    if (download)
        n += snprintf(head + n, sizeof(head) - n, "Content-Disposition: attachment; filename=\"%s\"\r\n", name);
    n += snprintf(head + n, sizeof(head) - n, "Connection: close\r\n\r\n");

    if (send_all(sock, head, (size_t)n) && count > 0 && !head_only)
        send_file_range(sock, fd, start, count);
    close(fd);
}

/* ------------------------------------------------------------------ */
/* MPEG-TS duration (for the HLS playlist)                              */
/* ------------------------------------------------------------------ */

// Scan a block of TS packets for video PES timestamps. Returns the first
// (want_last=false) or the last PTS found, or -1.
static int64_t ts_scan_pts(const uint8_t *data, size_t len, bool want_last) {
    size_t i = 0;
    // Find packet alignment: two sync bytes 188 apart.
    while (i + TS_PACKET < len && !(data[i] == 0x47 && data[i + TS_PACKET] == 0x47))
        i++;
    int64_t found = -1;
    for (; i + TS_PACKET <= len; i += TS_PACKET) {
        const uint8_t *p = data + i;
        if (p[0] != 0x47 || !(p[1] & 0x40))
            continue; // lost sync or no payload unit start
        int afc = (p[3] >> 4) & 3;
        size_t off = 4;
        if (afc == 2)
            continue;
        if (afc == 3)
            off += 1 + p[4];
        if (off + 14 > TS_PACKET)
            continue;
        const uint8_t *pes = p + off;
        if (pes[0] != 0 || pes[1] != 0 || pes[2] != 1 || (pes[3] & 0xF0) != 0xE0)
            continue; // only video streams
        if (!(pes[7] & 0x80))
            continue; // no PTS
        const uint8_t *t = pes + 9;
        int64_t pts = ((int64_t)(t[0] & 0x0E) << 29) | ((int64_t)t[1] << 22) |
                      ((int64_t)(t[2] & 0xFE) << 14) | ((int64_t)t[3] << 7) | (t[4] >> 1);
        if (!want_last)
            return pts;
        if (pts > found)
            found = pts;
    }
    return found;
}

// Clip length in seconds from the first and last video timestamps.
static double ts_duration(int fd, off_t size) {
    const size_t window = 1 << 20;
    uint8_t *block = malloc(window);
    if (!block)
        return 0;
    double seconds = 0;
    ssize_t n = pread(fd, block, window, 0);
    int64_t first = n > 0 ? ts_scan_pts(block, (size_t)n, false) : -1;
    off_t tail = size > (off_t)window ? size - (off_t)window : 0;
    n = pread(fd, block, window, tail);
    int64_t last = n > 0 ? ts_scan_pts(block, (size_t)n, true) : -1;
    if (first >= 0 && last >= 0) {
        if (last < first)
            last += (int64_t)1 << 33; // timestamp wrapped
        seconds = (double)(last - first) / 90000.0;
    }
    free(block);
    return seconds;
}

// Bytes in a segment of about this many seconds, on a TS packet boundary.
static off_t hls_segment_bytes(double bytes_per_s, int seconds) {
    off_t len = (off_t)(bytes_per_s * seconds);
    len -= len % TS_PACKET;
    return len < 256 * TS_PACKET ? 256 * TS_PACKET : len;
}

// HLS playlist that plays a .ts clip as byte ranges of the original file.
// Segment durations are proportional to their size; the player only uses
// them for the timeline, so small errors just shift seeking slightly.
static void serve_hls(int sock, const char *name) {
    char path[512];
    char dir[256];
    media_dir(dir, sizeof(dir));
    snprintf(path, sizeof(path), "%s%s", dir, name);

    int fd = open(path, O_RDONLY);
    struct stat st;
    if (fd < 0 || fstat(fd, &st) != 0 || st.st_size < TS_PACKET) {
        if (fd >= 0)
            close(fd);
        send_error(sock, 404, "Not Found", "not found");
        return;
    }
    if (clip_is_recording(&st)) {
        close(fd);
        send_error(sock, 409, "Conflict", "still recording");
        return;
    }
    double duration = ts_duration(fd, st.st_size);
    close(fd);
    if (duration <= 0.5)
        duration = (double)st.st_size / (2.5 * 1024 * 1024); // ~20 Mbit/s guess

    // Players fetch a whole segment before showing anything, and the goggles'
    // Wi-Fi is slower than the recording bitrate, so a short first segment
    // gets the first frame up quickly. Later ones stay short to keep seeking
    // and the next request cheap.
    double bytes_per_s = (double)st.st_size / duration;
    off_t first = hls_segment_bytes(bytes_per_s, WEB_HLS_FIRST_S);
    off_t seg = hls_segment_bytes(bytes_per_s, WEB_HLS_SEGMENT_S);

    buf_t b = {0};
    buf_printf(&b, "#EXTM3U\n#EXT-X-VERSION:4\n#EXT-X-PLAYLIST-TYPE:VOD\n"
                   "#EXT-X-TARGETDURATION:%d\n#EXT-X-MEDIA-SEQUENCE:0\n",
               WEB_HLS_SEGMENT_S + 1);
    for (off_t off = 0; off < st.st_size;) {
        off_t want = off == 0 ? first : seg;
        off_t len = st.st_size - off < want ? st.st_size - off : want;
        buf_printf(&b, "#EXTINF:%.3f,\n#EXT-X-BYTERANGE:%lld@%lld\n/media/",
                   (double)len / bytes_per_s, (long long)len, (long long)off);
        buf_url_enc(&b, name);
        buf_puts(&b, "\n");
        off += len;
    }
    buf_puts(&b, "#EXT-X-ENDLIST\n");
    if (b.failed)
        send_error(sock, 500, "Internal Server Error", "out of memory");
    else
        send_response(sock, 200, "OK", "application/vnd.apple.mpegurl", b.data, b.len, NULL);
    free(b.data);
}

/* ------------------------------------------------------------------ */
/* API                                                                 */
/* ------------------------------------------------------------------ */

static void api_status(int sock) {
    char version[64] = "";
    char path[256];
    snprintf(path, sizeof(path), "%s/version", path_app());
    FILE *fp = fopen(path, "r");
    if (fp) {
        if (fgets(version, sizeof(version), fp))
            version[strcspn(version, "\r\n")] = 0;
        fclose(fp);
    }

    long long free_mb = 0, total_mb = 0;
    struct statvfs vfs;
    bool sd = sdcard_mounted();
    if (sd && statvfs(path_extsd(), &vfs) == 0) {
        free_mb = ((long long)vfs.f_bavail * vfs.f_frsize) >> 20;
        total_mb = ((long long)vfs.f_blocks * vfs.f_frsize) >> 20;
    }

    buf_t b = {0};
    buf_puts(&b, "{\"version\":");
    buf_json_str(&b, version);
    buf_printf(&b, ",\"recording\":%s,\"sd\":%s,\"free_mb\":%lld,\"total_mb\":%lld}",
               atomic_load(&dvr_is_recording) ? "true" : "false", sd ? "true" : "false",
               free_mb, total_mb);
    send_json(sock, &b);
    free(b.data);
}

// Star markers saved by the goggles: "m:ss star" lines in <clip>.star.txt.
static void add_star_markers(buf_t *b, const char *dir, const char *name) {
    char path[512];
    snprintf(path, sizeof(path), "%s%s" REC_starSUFFIX, dir, name);
    buf_puts(b, ",\"markers\":[");
    FILE *fp = fopen(path, "r");
    if (fp) {
        char line[64];
        bool first = true;
        unsigned m, s;
        while (fgets(line, sizeof(line), fp)) {
            if (sscanf(line, "%u:%u", &m, &s) == 2) {
                buf_printf(b, "%s%u", first ? "" : ",", m * 60 + s);
                first = false;
            }
        }
        fclose(fp);
    }
    buf_puts(b, "]");
}

static bool sibling_exists(const char *dir, const char *label, const char *ext) {
    char path[512];
    struct stat st;
    snprintf(path, sizeof(path), "%s%s.%s", dir, label, ext);
    return stat(path, &st) == 0;
}

static void api_clips(int sock) {
    char dir[256];
    media_dir(dir, sizeof(dir));

    buf_t b = {0};
    buf_puts(&b, "{\"clips\":[");
    DIR *d = opendir(dir);
    bool first = true;
    if (d) {
        struct dirent *e;
        while ((e = readdir(d))) {
            if (e->d_name[0] == '.' || !is_clip(e->d_name) || strlen(e->d_name) >= WEB_NAME_MAX)
                continue;
            char path[512];
            struct stat st;
            snprintf(path, sizeof(path), "%s%s", dir, e->d_name);
            if (stat(path, &st) != 0 || !S_ISREG(st.st_mode))
                continue;

            char label[WEB_NAME_MAX];
            snprintf(label, sizeof(label), "%s", e->d_name);
            *strrchr(label, '.') = 0;

            buf_puts(&b, first ? "{" : ",{");
            first = false;
            buf_puts(&b, "\"name\":");
            buf_json_str(&b, e->d_name);
            buf_puts(&b, ",\"label\":");
            buf_json_str(&b, label);
            buf_printf(&b, ",\"type\":\"%s\",\"size\":%lld,\"mtime\":%lld",
                       ext_is(e->d_name, REC_packTS) ? "ts" : "mp4",
                       (long long)st.st_size, (long long)st.st_mtime);
            buf_printf(&b, ",\"hot\":%s,\"recording\":%s,\"thumb\":%s,\"osd\":%s,\"srt\":%s",
                       strncmp(e->d_name, REC_hotPREFIX, strlen(REC_hotPREFIX)) == 0 ? "true" : "false",
                       clip_is_recording(&st) ? "true" : "false",
                       sibling_exists(dir, label, REC_packJPG) ? "true" : "false",
                       sibling_exists(dir, label, REC_osdFileTYPE) ? "true" : "false",
                       sibling_exists(dir, label, REC_srtFileTYPE) ? "true" : "false");
            add_star_markers(&b, dir, e->d_name);
            buf_puts(&b, "}");
        }
        closedir(d);
    }
    buf_printf(&b, "],\"recording\":%s}", atomic_load(&dvr_is_recording) ? "true" : "false");
    send_json(sock, &b);
    free(b.data);
}

// Check a clip name from a request and stat it. Sends the error itself.
static bool clip_for_change(int sock, const char *name, const char *dir, struct stat *st) {
    char path[512];
    if (!name_is_safe(name) || !is_clip(name)) {
        send_error(sock, 400, "Bad Request", "bad clip name");
        return false;
    }
    snprintf(path, sizeof(path), "%s%s", dir, name);
    if (stat(path, st) != 0) {
        send_error(sock, 404, "Not Found", "not found");
        return false;
    }
    if (clip_is_recording(st)) {
        send_error(sock, 409, "Conflict", "still recording");
        return false;
    }
    return true;
}

// Rename a clip and its thumbnail, star markers, OSD and subtitle files, the same way
// the goggles' playback page marks a favourite (hot_ prefix).
static bool rename_clip(const char *dir, const char *name, const char *new_label) {
    const char *dot = strrchr(name, '.');
    char label[WEB_NAME_MAX];
    snprintf(label, sizeof(label), "%.*s", (int)(dot - name), name);
    const char *ext = dot + 1;

    char from[512], to[512];
    snprintf(to, sizeof(to), "%s%s.%s", dir, new_label, ext);
    struct stat st;
    if (stat(to, &st) == 0)
        return false; // never overwrite another clip
    snprintf(from, sizeof(from), "%s%s", dir, name);
    if (rename(from, to) != 0)
        return false;

    snprintf(from, sizeof(from), "%s%s." REC_packJPG, dir, label);
    snprintf(to, sizeof(to), "%s%s." REC_packJPG, dir, new_label);
    rename(from, to);
    snprintf(from, sizeof(from), "%s%s" REC_starSUFFIX, dir, name);
    snprintf(to, sizeof(to), "%s%s.%s" REC_starSUFFIX, dir, new_label, ext);
    rename(from, to);
    snprintf(from, sizeof(from), "%s%s." REC_osdFileTYPE, dir, label);
    snprintf(to, sizeof(to), "%s%s." REC_osdFileTYPE, dir, new_label);
    rename(from, to);
    snprintf(from, sizeof(from), "%s%s." REC_srtFileTYPE, dir, label);
    snprintf(to, sizeof(to), "%s%s." REC_srtFileTYPE, dir, new_label);
    rename(from, to);
    return true;
}

static void api_clip_star(int sock, const char *form, bool star) {
    char dir[256], name[WEB_NAME_MAX] = "";
    struct stat st;
    media_dir(dir, sizeof(dir));
    form_get(form, "name", name, sizeof(name));
    if (!clip_for_change(sock, name, dir, &st))
        return;

    size_t hot_len = strlen(REC_hotPREFIX);
    bool is_hot = strncmp(name, REC_hotPREFIX, hot_len) == 0;
    if (is_hot == star) {
        send_ok(sock);
        return;
    }
    char label[WEB_NAME_MAX];
    snprintf(label, sizeof(label), "%.*s", (int)(strrchr(name, '.') - name), name);
    char new_label[WEB_NAME_MAX + 8];
    if (star)
        snprintf(new_label, sizeof(new_label), "%s%s", REC_hotPREFIX, label);
    else
        snprintf(new_label, sizeof(new_label), "%s", label + hot_len);

    if (!rename_clip(dir, name, new_label)) {
        send_error(sock, 409, "Conflict", "rename failed");
        return;
    }
    send_ok(sock);
}

// Delete a clip and the files that belong to it (thumbnail, star markers,
// OSD and subtitles): exact names only, so "a.ts" never takes "a.b.ts".
static void api_clip_delete(int sock, const char *form) {
    char dir[256], name[WEB_NAME_MAX] = "";
    struct stat st;
    media_dir(dir, sizeof(dir));
    form_get(form, "name", name, sizeof(name));
    if (!clip_for_change(sock, name, dir, &st))
        return;

    char label[WEB_NAME_MAX];
    snprintf(label, sizeof(label), "%.*s", (int)(strrchr(name, '.') - name), name);
    char path[512];
    snprintf(path, sizeof(path), "%s%s", dir, name);
    if (unlink(path) != 0) {
        send_error(sock, 500, "Internal Server Error", "delete failed");
        return;
    }
    snprintf(path, sizeof(path), "%s%s" REC_starSUFFIX, dir, name);
    unlink(path);
    // Thumbnail, OSD and subtitles are named by label: keep them if a clip
    // with the same label in the other format is still there.
    if (!sibling_exists(dir, label, REC_packTS) && !sibling_exists(dir, label, REC_packMP4)) {
        static const char *const sibling_ext[] = {REC_packJPG, REC_osdFileTYPE, REC_srtFileTYPE};
        for (size_t i = 0; i < sizeof(sibling_ext) / sizeof(sibling_ext[0]); i++) {
            snprintf(path, sizeof(path), "%s%s.%s", dir, label, sibling_ext[i]);
            unlink(path);
        }
    }

    pthread_mutex_lock(&lvgl_mutex);
    sdcard_update_free_size(); // status bar free space
    pthread_mutex_unlock(&lvgl_mutex);
    send_ok(sock);
}

static void api_settings_get(int sock) {
    size_t size = 16 * 1024;
    char *out = malloc(size);
    if (!out) {
        send_error(sock, 500, "Internal Server Error", "out of memory");
        return;
    }
    pthread_mutex_lock(&lvgl_mutex);
    int n = web_settings_json(out, size);
    pthread_mutex_unlock(&lvgl_mutex);
    if (n < 0)
        send_error(sock, 500, "Internal Server Error", "settings too large");
    else
        send_response(sock, 200, "OK", "application/json", out, (size_t)n, NULL);
    free(out);
}

static void api_settings_set(int sock, const char *form) {
    char key[64] = "", value[32] = "";
    if (!form_get(form, "key", key, sizeof(key)) || !form_get(form, "value", value, sizeof(value))) {
        send_error(sock, 400, "Bad Request", "key and value needed");
        return;
    }
    char *end = NULL;
    long v = strtol(value, &end, 10);
    if (!end || *end) {
        send_error(sock, 400, "Bad Request", "value must be a number");
        return;
    }
    pthread_mutex_lock(&lvgl_mutex);
    bool ok = web_settings_set(key, (int)v);
    pthread_mutex_unlock(&lvgl_mutex);
    if (ok)
        api_settings_get(sock);
    else
        send_error(sock, 400, "Bad Request", "unknown setting or value");
}

/* ------------------------------------------------------------------ */
/* Request handling                                                    */
/* ------------------------------------------------------------------ */

typedef struct {
    char method[8];
    char path[WEB_REQ_MAX];
    char query[WEB_REQ_MAX];
    char range[96];
    char origin[128];
    char host[128];
    char token[WEB_TOKEN_HEX + 1]; // hdz_auth cookie
    bool xhdz;                     // "X-HDZ: 1" header (POSTs from the app)
    long content_length;
    // A body too big for the form buffer (a logo upload) is left on the
    // socket; these are the bytes of it that came in with the headers.
    bool body_pending;
    size_t pre_len;
    char pre[WEB_REQ_MAX];
} request_t;

// Copy a header value (after "Name:") up to the end of its line.
static void header_value(const char *v, char *out, size_t size) {
    while (*v == ' ' || *v == '\t')
        v++;
    snprintf(out, size, "%.*s", (int)strcspn(v, "\r\n"), v);
}

static void cookie_token(const char *v, char *out, size_t size) {
    out[0] = 0;
    const size_t klen = strlen(WEB_COOKIE "=");
    for (const char *p = v; *p && *p != '\r' && *p != '\n';) {
        while (*p == ' ' || *p == ';')
            p++;
        if (strncmp(p, WEB_COOKIE "=", klen) == 0) {
            p += klen;
            snprintf(out, size, "%.*s", (int)strcspn(p, "; \r\n"), p);
            return;
        }
        p += strcspn(p, ";\r\n");
    }
}

// Read headers (and any bytes of the body that came with them).
static bool read_request(int sock, request_t *req, char *body, size_t body_size) {
    char raw[WEB_REQ_MAX + 1];
    size_t len = 0;
    char *header_end = NULL;
    while (!header_end) {
        if (len >= WEB_REQ_MAX)
            return false;
        ssize_t n = recv(sock, raw + len, WEB_REQ_MAX - len, 0);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        len += (size_t)n;
        raw[len] = 0;
        header_end = strstr(raw, "\r\n\r\n");
    }
    *header_end = 0;
    char *rest = header_end + 4;
    size_t rest_len = len - (size_t)(rest - raw);

    char target[WEB_REQ_MAX];
    if (sscanf(raw, "%7s %4095s", req->method, target) != 2)
        return false;
    char *q = strchr(target, '?');
    req->query[0] = 0;
    if (q) {
        *q = 0;
        snprintf(req->query, sizeof(req->query), "%s", q + 1);
    }
    snprintf(req->path, sizeof(req->path), "%s", target);
    url_decode(req->path);

    req->range[0] = req->origin[0] = req->host[0] = req->token[0] = 0;
    req->xhdz = false;
    req->content_length = 0;
    for (char *line = strstr(raw, "\r\n"); line; line = strstr(line, "\r\n")) {
        line += 2;
        if (strncasecmp(line, "Range:", 6) == 0) {
            header_value(line + 6, req->range, sizeof(req->range));
        } else if (strncasecmp(line, "Origin:", 7) == 0) {
            header_value(line + 7, req->origin, sizeof(req->origin));
        } else if (strncasecmp(line, "Host:", 5) == 0) {
            header_value(line + 5, req->host, sizeof(req->host));
        } else if (strncasecmp(line, "Cookie:", 7) == 0) {
            if (!req->token[0])
                cookie_token(line + 7, req->token, sizeof(req->token));
        } else if (strncasecmp(line, "X-HDZ:", 6) == 0) {
            char v[8];
            header_value(line + 6, v, sizeof(v));
            req->xhdz = strcmp(v, "1") == 0;
        } else if (strncasecmp(line, "Content-Length:", 15) == 0) {
            req->content_length = atol(line + 15);
        }
    }

    body[0] = 0;
    req->body_pending = false;
    req->pre_len = 0;
    if (req->content_length < 0)
        return false;
    if ((size_t)req->content_length >= body_size) {
        // streamed by the handler (only /api/logo and /api/osdfont/upload take one)
        req->pre_len = rest_len < (size_t)req->content_length ? rest_len : (size_t)req->content_length;
        memcpy(req->pre, rest, req->pre_len);
        req->body_pending = true;
        return true;
    }
    size_t have = rest_len < (size_t)req->content_length ? rest_len : (size_t)req->content_length;
    memcpy(body, rest, have);
    while (have < (size_t)req->content_length) {
        ssize_t n = recv(sock, body + have, (size_t)req->content_length - have, 0);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        have += (size_t)n;
    }
    body[have] = 0;
    return true;
}

static void api_login(int sock, const char *form) {
    char pin[16] = "";
    form_get(form, "pin", pin, sizeof(pin));
    time_t now = time(NULL);

    pthread_mutex_lock(&login_lock);
    if (now < login_locked_until) {
        pthread_mutex_unlock(&login_lock);
        send_error(sock, 429, "Too Many Requests", "too many tries, wait a minute");
        return;
    }
    bool ok = secret_equal(pin, web_pin, WEB_PIN_LEN);
    if (ok) {
        login_fails = 0;
    } else if (++login_fails >= WEB_LOGIN_MAX_FAILS) {
        login_fails = 0;
        login_locked_until = now + WEB_LOGIN_LOCK_S;
    }
    pthread_mutex_unlock(&login_lock);

    if (!ok) {
        send_error(sock, 403, "Forbidden", "wrong PIN");
        return;
    }
    char cookie[160];
    snprintf(cookie, sizeof(cookie),
             "Set-Cookie: " WEB_COOKIE "=%s; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict\r\n",
             web_token);
    send_response(sock, 200, "OK", "application/json", "{\"ok\":true}", 11, cookie);
}

// A POST must come from the app itself: the custom header can't be sent
// cross-origin without a CORS preflight (which is never answered), and a
// browser's Origin, when sent, must name this host.
static bool post_is_same_origin(const request_t *req) {
    if (!req->xhdz)
        return false;
    if (!req->origin[0])
        return true;
    char expect[160];
    snprintf(expect, sizeof(expect), "http://%s", req->host);
    return req->host[0] && strcasecmp(req->origin, expect) == 0;
}

/* ------------------------------------------------------------------ */
/* Theme and logo (from the web theme editor)                          */
/* ------------------------------------------------------------------ */

static void logo_path(char *out, size_t size) {
    snprintf(out, size, "%s/logo.png", path_extsd());
}

static void api_theme_get(int sock) {
    static const char *const keys[] = {"bar_bg", "panel_bg", "primary", "menu_border", "select_bg",
                                       "slider_active", "title_text", "go", "go_bright", "go_dim"};
    char name[40], v[16], path[256];
    struct stat st;
    buf_t b = {0};

    pthread_mutex_lock(&lvgl_mutex);
    int id = g_setting.theme.id, logo_mode = g_setting.logo.mode;
    pthread_mutex_unlock(&lvgl_mutex);
    theme_custom_name(name, sizeof(name));
    logo_path(path, sizeof(path));

    buf_printf(&b, "{\"id\":%d,\"logo_mode\":%d,\"sdcard\":%s,\"logo\":%s,\"name\":", id, logo_mode,
               sdcard_mounted() ? "true" : "false", stat(path, &st) == 0 ? "true" : "false");
    buf_json_str(&b, name);
    buf_puts(&b, ",\"colors\":{");
    for (size_t i = 0; i < sizeof(keys) / sizeof(keys[0]); i++) {
        ini_gets("theme_custom", keys[i], "", v, sizeof(v), SETTING_INI);
        buf_printf(&b, "%s\"%s\":", i ? "," : "", keys[i]);
        buf_json_str(&b, v);
    }
    buf_puts(&b, "}}");
    send_json(sock, &b);
    free(b.data);
}

// Body: the editor's theme.ini text. ?apply=1 also switches Colors to Custom.
static void api_theme_set(int sock, const char *text, const char *query) {
    char err[64] = "", apply[4] = "";
    form_get(query, "apply", apply, sizeof(apply));
    pthread_mutex_lock(&lvgl_mutex);
    bool ok = theme_custom_save_text(text, err, sizeof(err));
    if (ok && apply[0] == '1') {
        g_setting.theme.id = UI_THEME_CUSTOM;
        ini_putl("theme", "id", g_setting.theme.id, SETTING_INI);
    }
    pthread_mutex_unlock(&lvgl_mutex);
    if (!ok) {
        send_error(sock, 400, "Bad Request", err);
        return;
    }
    api_theme_get(sock);
}

// Body: a PNG, saved as logo.png on the SD card and shown straight away.
// A small file arrives whole in the form buffer (body); a larger one is
// streamed from the socket after the bytes in req->pre.
static void api_logo_set(int sock, request_t *req, const char *body) {
    static const uint8_t png_sig[8] = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    const long total = req->content_length;
    if (total <= (long)sizeof(png_sig) || total > WEB_LOGO_MAX) {
        send_error(sock, 413, "Payload Too Large", "logo must be a PNG under 512 KB");
        return;
    }
    if (!sdcard_mounted()) {
        send_error(sock, 409, "Conflict", "no SD card");
        return;
    }

    uint8_t *data = malloc((size_t)total);
    if (!data) {
        send_error(sock, 500, "Internal Server Error", "out of memory");
        return;
    }
    size_t have = req->body_pending ? req->pre_len : (size_t)total;
    memcpy(data, req->body_pending ? req->pre : body, have);
    while (have < (size_t)total) {
        ssize_t n = recv(sock, data + have, (size_t)total - have, 0);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            free(data);
            return; // phone went away
        }
        have += (size_t)n;
    }
    if (memcmp(data, png_sig, sizeof(png_sig)) != 0) {
        free(data);
        send_error(sock, 415, "Unsupported Media Type", "not a PNG file");
        return;
    }
    // Check what the status bar loader checks (size up to 1024x1024) and that
    // the file is complete, so a bad upload never replaces a working logo.
    static const uint8_t iend[8] = {0, 0, 0, 0, 'I', 'E', 'N', 'D'};
    const uint32_t w = total >= 24 ? (uint32_t)data[16] << 24 | data[17] << 16 | data[18] << 8 | data[19] : 0;
    const uint32_t h = total >= 24 ? (uint32_t)data[20] << 24 | data[21] << 16 | data[22] << 8 | data[23] : 0;
    if (total < 45 || memcmp(data + 12, "IHDR", 4) != 0 || memcmp(data + total - 12, iend, 8) != 0) {
        free(data);
        send_error(sock, 400, "Bad Request", "PNG file is incomplete");
        return;
    }
    if (w == 0 || h == 0 || w > 1024 || h > 1024) {
        free(data);
        send_error(sock, 400, "Bad Request", "logo must be at most 1024x1024 pixels");
        return;
    }

    char path[256], tmp[272];
    logo_path(path, sizeof(path));
    snprintf(tmp, sizeof(tmp), "%s.part", path);
    // One upload at a time: concurrent requests would share logo.png.part.
    static pthread_mutex_t logo_lock = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&logo_lock);
    FILE *f = fopen(tmp, "wb");
    bool ok = f && fwrite(data, 1, (size_t)total, f) == (size_t)total;
    if (f) {
        ok = fflush(f) == 0 && ok;
        fsync(fileno(f));
        ok = fclose(f) == 0 && ok;
    }
    free(data);
    if (!ok || rename(tmp, path) != 0) {
        unlink(tmp);
        pthread_mutex_unlock(&logo_lock);
        send_error(sock, 500, "Internal Server Error", "couldn't write the SD card");
        return;
    }
    pthread_mutex_unlock(&logo_lock);

    pthread_mutex_lock(&lvgl_mutex);
    g_setting.logo.mode = SETTING_LOGO_SDCARD;
    ini_putl("logo", "mode", g_setting.logo.mode, SETTING_INI);
    statusbar_update_logo();
    pthread_mutex_unlock(&lvgl_mutex);
    LOGI("web: new logo.png, %ld bytes", total);
    api_theme_get(sock);
}

/* ------------------------------------------------------------------ */
/* Custom FC OSD fonts (resource/OSD/FONTS/<name>/ on the SD card)     */
/* ------------------------------------------------------------------ */

static void api_osdfont_get(int sock) {
    static char names[OSD_FONT_LIST_MAX][OSD_FONT_NAME_MAX];
    static pthread_mutex_t list_lock = PTHREAD_MUTEX_INITIALIZER;
    char cur[OSD_FONT_NAME_MAX];
    uint32_t color;
    buf_t b = {0};

    osd_font_get(cur, sizeof(cur), &color);
    buf_printf(&b, "{\"sdcard\":%s,\"color\":\"%06X\",\"font\":", sdcard_mounted() ? "true" : "false",
               (unsigned)color);
    buf_json_str(&b, cur);
    buf_puts(&b, ",\"fonts\":[");
    pthread_mutex_lock(&list_lock);
    int n = osd_font_list(names, OSD_FONT_LIST_MAX);
    for (int i = 0; i < n; i++) {
        if (i)
            buf_puts(&b, ",");
        buf_json_str(&b, names[i]);
    }
    pthread_mutex_unlock(&list_lock);
    buf_puts(&b, "]}");
    send_json(sock, &b);
    free(b.data);
}

// True if the 54-byte header is a sheet the OSD font loader takes and the
// file (total bytes) holds all of its pixel rows.
static bool font_bmp_header_ok(const uint8_t *h, long total) {
    if (h[0] != 'B' || h[1] != 'M')
        return false;
    const int32_t w = (int32_t)(h[18] | h[19] << 8 | h[20] << 16 | (uint32_t)h[21] << 24);
    int32_t ht = (int32_t)(h[22] | h[23] << 8 | h[24] << 16 | (uint32_t)h[25] << 24);
    const int bits = h[28] | h[29] << 8;
    const uint32_t comp = h[30] | h[31] << 8 | h[32] << 16 | (uint32_t)h[33] << 24;
    if (ht < 0)
        ht = -ht;
    if (bits != 24 || comp != 0)
        return false;
    static const int gw[] = {OSD_WIDTH_HD, OSD_WIDTH_FHD}, gh[] = {OSD_HEIGHT_HD, OSD_HEIGHT_FHD};
    for (int i = 0; i < 2; i++)
        for (int bd = 0; bd <= OSD_BOUNDRY_1; bd += OSD_BOUNDRY_1)
            if (w == (gw[i] + bd) * OSD_HNUM + bd && ht == (gh[i] + bd) * OSD_VNUM + bd) {
                // same check as the loader: pixel offset + padded rows fit
                const uint32_t off = h[10] | h[11] << 8 | h[12] << 16 | (uint32_t)h[13] << 24;
                const uint32_t clr = h[46] | h[47] << 8 | h[48] << 16 | (uint32_t)h[49] << 24;
                const long start = off >= 54 && off < (uint32_t)total ? (long)off : 54 + (long)clr;
                const long rows = (long)(((uint32_t)w * 3 + 3) & ~3u) * ht;
                return start + rows <= total;
            }
    return false;
}

// ?name=<font folder>&file=BTFL_000.bmp (or BTFL_FHD_000.bmp, INAV_..., ...)
// Body: the 24-bit BMP sheet, streamed to the SD card.
static void api_osdfont_upload(int sock, request_t *req, const char *body, const char *query) {
    char name[OSD_FONT_NAME_MAX + 8] = "", file[32] = "";
    form_get(query, "name", name, sizeof(name));
    form_get(query, "file", file, sizeof(file));
    const long total = req->content_length;
    if (!osd_font_name_valid(name) || !osd_font_file_valid(file)) {
        send_error(sock, 400, "Bad Request", "bad font or file name");
        return;
    }
    if (total < 54 || total > WEB_FONT_MAX) {
        send_error(sock, 413, "Payload Too Large", "font sheet must be a BMP under 8 MB");
        return;
    }
    if (!sdcard_mounted()) {
        send_error(sock, 409, "Conflict", "no SD card");
        return;
    }

    char dir[256], path[320], tmp[336];
    snprintf(dir, sizeof(dir), "%s/resource", path_extsd());
    mkdir(dir, 0755);
    snprintf(dir, sizeof(dir), "%s/resource/OSD", path_extsd());
    mkdir(dir, 0755);
    snprintf(dir, sizeof(dir), "%s/" OSD_FONT_DIR, path_extsd());
    mkdir(dir, 0755);
    osd_font_dir(dir, sizeof(dir), name);
    mkdir(dir, 0755);
    snprintf(path, sizeof(path), "%s/%s", dir, file);
    snprintf(tmp, sizeof(tmp), "%s.part", path);

    static pthread_mutex_t font_upload_lock = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&font_upload_lock);
    FILE *f = fopen(tmp, "wb");
    if (!f) {
        pthread_mutex_unlock(&font_upload_lock);
        send_error(sock, 500, "Internal Server Error", "couldn't write the SD card");
        return;
    }
    uint8_t head[54];
    size_t have = req->body_pending ? req->pre_len : (size_t)total;
    const uint8_t *first = (const uint8_t *)(req->body_pending ? req->pre : body);
    size_t hlen = have < sizeof(head) ? have : sizeof(head);
    memcpy(head, first, hlen);
    bool ok = fwrite(first, 1, have, f) == have;
    static __thread uint8_t chunk[16384];
    while (ok && have < (size_t)total) {
        size_t want = (size_t)total - have;
        ssize_t n = recv(sock, chunk, want < sizeof(chunk) ? want : sizeof(chunk), 0);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            ok = false;
            break;
        }
        if (hlen < sizeof(head)) {
            size_t c = sizeof(head) - hlen < (size_t)n ? sizeof(head) - hlen : (size_t)n;
            memcpy(head + hlen, chunk, c);
            hlen += c;
        }
        ok = fwrite(chunk, 1, (size_t)n, f) == (size_t)n;
        have += (size_t)n;
    }
    ok = fflush(f) == 0 && ok;
    fsync(fileno(f));
    ok = fclose(f) == 0 && ok;
    const bool header_ok = hlen == sizeof(head) && font_bmp_header_ok(head, total);
    if (!ok || !header_ok || rename(tmp, path) != 0) {
        unlink(tmp);
        rmdir(dir); // only goes if it's empty: a new font that never got a sheet
        pthread_mutex_unlock(&font_upload_lock);
        if (have < (size_t)total)
            return; // phone went away
        if (!header_ok)
            send_error(sock, 415, "Unsupported Media Type",
                       "not a font sheet: needs a 24-bit BMP of 16x32 glyphs (384x1152 or 576x1728)");
        else
            send_error(sock, 500, "Internal Server Error", "couldn't write the SD card");
        return;
    }
    pthread_mutex_unlock(&font_upload_lock);
    LOGI("web: osd font %s/%s, %ld bytes", name, file, total);

    // a sheet of the font in use changed: reload it
    char cur[OSD_FONT_NAME_MAX];
    osd_font_get(cur, sizeof(cur), NULL);
    if (strcmp(cur, name) == 0)
        osd_reload_fc_fonts();
    api_osdfont_get(sock);
}

// Form: font=<name or empty for built-in>&color=RRGGBB
static void api_osdfont_select(int sock, const char *form) {
    char name[OSD_FONT_NAME_MAX + 8] = "", col[16] = "";
    uint32_t color;
    osd_font_get(NULL, 0, &color);
    bool has_font = form_get(form, "font", name, sizeof(name));
    char cur[OSD_FONT_NAME_MAX];
    osd_font_get(cur, sizeof(cur), NULL);
    if (!has_font)
        snprintf(name, sizeof(name), "%s", cur);
    if (form_get(form, "color", col, sizeof(col))) {
        const char *c = col[0] == '#' ? col + 1 : col;
        char *end;
        unsigned long v = strtoul(c, &end, 16);
        if (strlen(c) != 6 || *end) {
            send_error(sock, 400, "Bad Request", "color must be RRGGBB");
            return;
        }
        color = (uint32_t)v;
    }
    if (name[0]) {
        char dir[256];
        struct stat st;
        osd_font_dir(dir, sizeof(dir), name);
        if (!osd_font_name_valid(name) || stat(dir, &st) != 0 || !S_ISDIR(st.st_mode)) {
            send_error(sock, 404, "Not Found", "no such font on the SD card");
            return;
        }
    }
    osd_font_select(name, color);
    api_osdfont_get(sock);
}

static void api_osdfont_delete(int sock, const char *form) {
    char name[OSD_FONT_NAME_MAX + 8] = "";
    form_get(form, "font", name, sizeof(name));
    if (!osd_font_delete(name)) {
        send_error(sock, 404, "Not Found", "no such font on the SD card");
        return;
    }
    api_osdfont_get(sock);
}

/* ------------------------------------------------------------------ */
/* FC OSD layout (move/hide blocks, shift the whole OSD)               */
/* ------------------------------------------------------------------ */

static void api_osdlayout_get(int sock) {
    osd_layout_t l;
    uint32_t color;
    buf_t b = {0};
    osd_layout_get(&l);
    osd_font_get(NULL, 0, &color);
    buf_printf(&b, "{\"shift\":[%d,%d],\"max_shift\":%d,\"max_blocks\":%d,\"cols\":%d,\"rows\":%d,\"color\":\"%06X\",\"variant\":",
               l.shift_x, l.shift_y, OSD_LAYOUT_SHIFT_MAX, OSD_LAYOUT_BLOCKS, HD_HMAX, HD_VMAX, (unsigned)color);
    char variant[5];
    memcpy(variant, fc_variant, 4);
    variant[4] = 0;
    for (int i = 0; i < 4; i++)
        if ((unsigned char)variant[i] < 0x20 || (unsigned char)variant[i] > 0x7e)
            variant[i] = '?';
    buf_json_str(&b, variant);
    buf_puts(&b, ",\"blocks\":[");
    for (int i = 0; i < l.count; i++) {
        const osd_block_t *k = &l.block[i];
        buf_printf(&b, "%s[%d,%d,%d,%d,%d,%d,%d]", i ? "," : "", k->row, k->col, k->rows, k->cols, k->to_row,
                   k->to_col, k->hide ? 1 : 0);
    }
    // what the FC is sending right now, before the layout
    buf_puts(&b, "],\"grid\":[");
    for (int r = 0; r < HD_VMAX; r++)
        for (int c = 0; c < HD_HMAX; c++)
            buf_printf(&b, "%s%u", r || c ? "," : "", (unsigned)(fc_osd[r][c] & 0x1ff));
    buf_puts(&b, "]}");
    send_json(sock, &b);
    free(b.data);
}

// Form: shift=x,y&blocks=row,col,rows,cols,to_row,to_col,hide;...
static void api_osdlayout_set(int sock, const char *form) {
    char shift[32] = "", blocks[WEB_BODY_MAX] = "", err[64] = "";
    osd_layout_t l = {0};
    form_get(form, "shift", shift, sizeof(shift));
    form_get(form, "blocks", blocks, sizeof(blocks));
    int sx = 0, sy = 0;
    if (shift[0] && sscanf(shift, "%d,%d", &sx, &sy) != 2) {
        send_error(sock, 400, "Bad Request", "shift must be x,y");
        return;
    }
    if (sx < -OSD_LAYOUT_SHIFT_MAX || sx > OSD_LAYOUT_SHIFT_MAX || sy < -OSD_LAYOUT_SHIFT_MAX || sy > OSD_LAYOUT_SHIFT_MAX) {
        send_error(sock, 400, "Bad Request", "shift out of range");
        return;
    }
    l.shift_x = (int8_t)sx;
    l.shift_y = (int8_t)sy;
    for (char *p = blocks; *p;) {
        char *end = strchr(p, ';');
        if (end)
            *end = 0;
        if (*p) {
            int v[7];
            if (l.count >= OSD_LAYOUT_BLOCKS ||
                sscanf(p, "%d,%d,%d,%d,%d,%d,%d", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6]) != 7) {
                send_error(sock, 400, "Bad Request", "bad block list");
                return;
            }
            for (int i = 0; i < 6; i++)
                if (v[i] < -1 || v[i] > HD_HMAX) {
                    send_error(sock, 400, "Bad Request", "block is off the grid");
                    return;
                }
            l.block[l.count++] = (osd_block_t){(int8_t)v[0], (int8_t)v[1], (int8_t)v[2], (int8_t)v[3],
                                               (int8_t)v[4], (int8_t)v[5], v[6] != 0};
        }
        if (!end)
            break;
        p = end + 1;
    }
    if (!osd_layout_set(&l, err, sizeof(err))) {
        send_error(sock, 400, "Bad Request", err);
        return;
    }
    api_osdlayout_get(sock);
}

static void handle_request(int sock) {
    static __thread request_t req;
    char body[WEB_BODY_MAX];
    if (!read_request(sock, &req, body, sizeof(body))) {
        send_error(sock, 400, "Bad Request", "bad request");
        return;
    }
    head_only = strcmp(req.method, "HEAD") == 0;
    const bool get = strcmp(req.method, "GET") == 0 || head_only;
    const bool post = strcmp(req.method, "POST") == 0;
    const char *form = body; // changes are taken from POST bodies only
    const char *p = req.path;
    char path[512], dir[256];

    if (post && !post_is_same_origin(&req)) {
        send_error(sock, 403, "Forbidden", "cross-origin request");
        return;
    }
    const bool is_public = (get && (strcmp(p, "/") == 0 || strcmp(p, "/index.html") == 0 ||
                                    strncmp(p, "/static/", 8) == 0)) ||
                           (post && strcmp(p, "/api/login") == 0);
    if (!is_public && !secret_equal(req.token, web_token, WEB_TOKEN_HEX)) {
        send_error(sock, 401, "Unauthorized", "pin");
        return;
    }
    if (req.body_pending && !(post && (strcmp(p, "/api/logo") == 0 || strcmp(p, "/api/osdfont/upload") == 0))) {
        send_error(sock, 413, "Payload Too Large", "request too large");
        return;
    }

    if (post && strcmp(p, "/api/login") == 0) {
        api_login(sock, form);
    } else if (get && (strcmp(p, "/") == 0 || strcmp(p, "/index.html") == 0)) {
        web_dir(dir, sizeof(dir));
        snprintf(path, sizeof(path), "%sindex.html", dir);
        serve_file(sock, path, "index.html", NULL, false, false);
    } else if (get && strncmp(p, "/static/", 8) == 0 && name_is_safe(p + 8)) {
        web_dir(dir, sizeof(dir));
        snprintf(path, sizeof(path), "%s%s", dir, p + 8);
        serve_file(sock, path, p + 8, req.range, false, true);
    } else if (get && strcmp(p, "/api/status") == 0) {
        api_status(sock);
    } else if (get && strcmp(p, "/api/clips") == 0) {
        api_clips(sock);
    } else if (get && strncmp(p, "/media/", 7) == 0 && name_is_safe(p + 7)) {
        const char *name = p + 7;
        struct stat st;
        media_dir(dir, sizeof(dir));
        snprintf(path, sizeof(path), "%s%s", dir, name);
        if (is_clip(name) && stat(path, &st) == 0 && clip_is_recording(&st)) {
            send_error(sock, 409, "Conflict", "still recording");
            return;
        }
        char dl[4] = "";
        form_get(req.query, "dl", dl, sizeof(dl));
        serve_file(sock, path, name, req.range, dl[0] == '1', !is_clip(name));
    } else if (get && strncmp(p, "/hls/", 5) == 0) {
        char name[WEB_NAME_MAX];
        size_t n = strlen(p + 5);
        if (n > 5 && n < sizeof(name) && strcmp(p + 5 + n - 5, ".m3u8") == 0) {
            snprintf(name, sizeof(name), "%.*s", (int)(n - 5), p + 5);
            if (name_is_safe(name) && ext_is(name, REC_packTS)) {
                serve_hls(sock, name);
                return;
            }
        }
        send_error(sock, 404, "Not Found", "not found");
    } else if (post && strcmp(p, "/api/clip/star") == 0) {
        api_clip_star(sock, form, true);
    } else if (post && strcmp(p, "/api/clip/unstar") == 0) {
        api_clip_star(sock, form, false);
    } else if (post && strcmp(p, "/api/clip/delete") == 0) {
        api_clip_delete(sock, form);
    } else if (get && strcmp(p, "/api/settings") == 0) {
        api_settings_get(sock);
    } else if (post && strcmp(p, "/api/settings") == 0) {
        api_settings_set(sock, form);
    } else if (get && strcmp(p, "/api/theme") == 0) {
        api_theme_get(sock);
    } else if (post && strcmp(p, "/api/theme") == 0) {
        api_theme_set(sock, body, req.query);
    } else if (get && strcmp(p, "/api/logo") == 0) {
        logo_path(path, sizeof(path));
        serve_file(sock, path, "logo.png", NULL, false, false);
    } else if (get && strcmp(p, "/api/osdlayout") == 0) {
        api_osdlayout_get(sock);
    } else if (post && strcmp(p, "/api/osdlayout") == 0) {
        api_osdlayout_set(sock, form);
    } else if (get && strcmp(p, "/api/osdlayout/sheet") == 0) {
        // the 720p FC font sheet in use, for drawing the layout preview
        osd_fc_font_file(0, path, sizeof(path));
        serve_file(sock, path, "font.bmp", NULL, false, false);
    } else if (get && strcmp(p, "/api/osdfont") == 0) {
        api_osdfont_get(sock);
    } else if (post && strcmp(p, "/api/osdfont/upload") == 0) {
        api_osdfont_upload(sock, &req, body, req.query);
    } else if (post && strcmp(p, "/api/osdfont/select") == 0) {
        api_osdfont_select(sock, form);
    } else if (post && strcmp(p, "/api/osdfont/delete") == 0) {
        api_osdfont_delete(sock, form);
    } else if (post && strcmp(p, "/api/logo") == 0) {
        api_logo_set(sock, &req, body);
    } else {
        send_error(sock, 404, "Not Found", "not found");
    }
}

static void lower_thread_priority(void) {
#if defined(__linux__)
    // Keep the menus, OSD and recorder ahead of phone requests.
    setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 10);
#endif
}

static void *client_thread(void *arg) {
    int sock = (int)(intptr_t)arg;
    lower_thread_priority();
    handle_request(sock);
    shutdown(sock, SHUT_WR);
    close(sock);
    atomic_fetch_sub(&web_clients, 1);
    return NULL;
}

static int open_listener(void) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0)
        return -1;
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in addr = {0};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(WEB_PORT);
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(fd, 8) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static void *server_thread(void *arg) {
    (void)arg;
    lower_thread_priority();

    // A phone that hangs up mid-transfer must not kill the goggle app.
    // SIGPIPE is raised on the writing thread, so blocking it here (and in
    // the client threads, which inherit the mask) is enough.
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &set, NULL);

    int listener;
    while ((listener = open_listener()) < 0) {
        LOGE("web: cannot listen on port %d (%s), retrying", WEB_PORT, strerror(errno));
        sleep(10);
    }
    LOGI("web: phone web app on port %d", WEB_PORT);

    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
    pthread_attr_setstacksize(&attr, 256 * 1024);

    for (;;) {
        int sock = accept(listener, NULL, NULL);
        if (sock < 0) {
            if (errno != EINTR)
                usleep(100 * 1000);
            continue;
        }
        struct timeval tv = {WEB_IO_TIMEOUT_S, 0};
        setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
#ifdef SO_NOSIGPIPE
        int one = 1;
        setsockopt(sock, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif

        if (atomic_fetch_add(&web_clients, 1) >= WEB_MAX_CLIENTS) {
            atomic_fetch_sub(&web_clients, 1);
            send_error(sock, 503, "Service Unavailable", "busy");
            close(sock);
            continue;
        }
        pthread_t tid;
        if (pthread_create(&tid, &attr, client_thread, (void *)(intptr_t)sock) != 0) {
            atomic_fetch_sub(&web_clients, 1);
            close(sock);
        }
    }
    return NULL;
}

void web_server_start(void) {
    if (!settings_get_bool("wifi", "web_app", true)) {
        LOGI("web: phone web app off ([wifi] web_app=0)");
        return;
    }
    pthread_once(&cred_once, load_credentials);
    pthread_t tid;
    if (pthread_create(&tid, NULL, server_thread, NULL) == 0)
        pthread_detach(tid);
}

#endif // !_WIN32
