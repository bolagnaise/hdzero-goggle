// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#include "wifi_networks.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <log/log.h>
#include <minIni.h>

#include "ui/page_common.h"
#include "util/system.h"

#if !defined(_WIN32)
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#endif

#define SAVED_SECTION "wifi_saved"
#define WPA_CTRL_DIR  "/var/log/wpa_supplicant"
#define WPA_CTRL_PATH WPA_CTRL_DIR "/wlan0"
#define WPA_SCAN_CFG  "/tmp/wpa_scan.conf"

/* ------------------------------------------------------------------ */
/* Saved networks                                                      */
/* ------------------------------------------------------------------ */

static bool is_hex_string(const char *s, size_t len);
static void supplicant_forget(const char *ssid);

static wifi_saved_t saved[WIFI_SAVED_MAX];
static int saved_count = 0;
static bool saved_loaded = false;

static void hex_encode(const char *in, char *out, size_t out_size) {
    static const char digits[] = "0123456789abcdef";
    size_t o = 0;
    for (; *in && o + 2 < out_size; in++) {
        out[o++] = digits[(unsigned char)*in >> 4];
        out[o++] = digits[(unsigned char)*in & 15];
    }
    out[o] = 0;
}

static int hex_digit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    c = (char)tolower((unsigned char)c);
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static bool hex_decode(const char *in, char *out, size_t out_size) {
    size_t o = 0;
    while (in[0] && in[1] && o + 1 < out_size) {
        int hi = hex_digit(in[0]), lo = hex_digit(in[1]);
        if (hi < 0 || lo < 0)
            return false;
        out[o++] = (char)(hi * 16 + lo);
        in += 2;
    }
    out[o] = 0;
    return *in == 0;
}

static void saved_store(void) {
    char key[32], hex[2 * (WIFI_PASSWD_MAX + 1) + 1];
    ini_putl(SAVED_SECTION, "count", saved_count, SETTING_INI);
    for (int i = 0; i < WIFI_SAVED_MAX; i++) {
        snprintf(key, sizeof(key), "ssid%d", i);
        if (i < saved_count) {
            hex_encode(saved[i].ssid, hex, sizeof(hex));
            ini_puts(SAVED_SECTION, key, hex, SETTING_INI);
            snprintf(key, sizeof(key), "pass%d", i);
            hex_encode(saved[i].passwd, hex, sizeof(hex));
            ini_puts(SAVED_SECTION, key, hex, SETTING_INI);
            snprintf(key, sizeof(key), "sec%d", i);
            ini_putl(SAVED_SECTION, key, saved[i].security, SETTING_INI);
        } else {
            ini_puts(SAVED_SECTION, key, NULL, SETTING_INI);
            snprintf(key, sizeof(key), "pass%d", i);
            ini_puts(SAVED_SECTION, key, NULL, SETTING_INI);
            snprintf(key, sizeof(key), "sec%d", i);
            ini_puts(SAVED_SECTION, key, NULL, SETTING_INI);
        }
    }
}

void wifi_saved_load(void) {
    char key[32], hex[2 * (WIFI_PASSWD_MAX + 1) + 1];
    saved_count = 0;
    // -1: the list was never written (first boot with this firmware).
    long count = ini_getl(SAVED_SECTION, "count", -1, SETTING_INI);
    for (int i = 0; i < count && i < WIFI_SAVED_MAX; i++) {
        wifi_saved_t *n = &saved[saved_count];
        snprintf(key, sizeof(key), "ssid%d", i);
        ini_gets(SAVED_SECTION, key, "", hex, sizeof(hex), SETTING_INI);
        if (!hex[0] || !hex_decode(hex, n->ssid, sizeof(n->ssid)) || !n->ssid[0])
            continue;
        snprintf(key, sizeof(key), "pass%d", i);
        ini_gets(SAVED_SECTION, key, "", hex, sizeof(hex), SETTING_INI);
        if (!hex_decode(hex, n->passwd, sizeof(n->passwd)))
            n->passwd[0] = 0;
        snprintf(key, sizeof(key), "sec%d", i);
        n->security = (wifi_security_t)ini_getl(SAVED_SECTION, key, WIFI_SEC_AUTO, SETTING_INI);
        saved_count++;
    }
    saved_loaded = true;

    // First boot with this firmware: keep the network that was set before.
    // An empty list the user emptied by forgetting networks stays empty.
    // The factory placeholder ("MySSID") is not a real network.
    if (count < 0 && g_setting.wifi.ssid[WIFI_MODE_STA][0] &&
        strcmp(g_setting.wifi.ssid[WIFI_MODE_STA], g_setting_defaults.wifi.ssid[WIFI_MODE_STA]) != 0)
        wifi_saved_remember(g_setting.wifi.ssid[WIFI_MODE_STA], g_setting.wifi.passwd[WIFI_MODE_STA], WIFI_SEC_AUTO);
}

static void saved_ensure_loaded(void) {
    if (!saved_loaded)
        wifi_saved_load();
}

int wifi_saved_count(void) {
    saved_ensure_loaded();
    return saved_count;
}

const wifi_saved_t *wifi_saved_get(int index) {
    saved_ensure_loaded();
    return index >= 0 && index < saved_count ? &saved[index] : NULL;
}

int wifi_saved_find(const char *ssid) {
    saved_ensure_loaded();
    for (int i = 0; i < saved_count; i++) {
        if (strcmp(saved[i].ssid, ssid) == 0)
            return i;
    }
    return -1;
}

static wifi_security_t effective_security(wifi_security_t sec, const char *passwd) {
    if (sec == WIFI_SEC_AUTO)
        return passwd[0] ? WIFI_SEC_WPA : WIFI_SEC_OPEN;
    return sec;
}

bool wifi_key_valid(wifi_security_t security, const char *passwd) {
    const size_t len = strlen(passwd);
    switch (effective_security(security, passwd)) {
    case WIFI_SEC_OPEN:
        return true;
    case WIFI_SEC_WEP:
        return len == 5 || len == 13 || is_hex_string(passwd, 10) || is_hex_string(passwd, 26);
    case WIFI_SEC_EAP:
        return false;
    default:
        return (len >= 8 && len <= 63) || is_hex_string(passwd, 64);
    }
}

bool wifi_saved_remember(const char *ssid, const char *passwd, wifi_security_t security) {
    if (!saved_loaded) {
        saved_loaded = true; // avoid recursion from the first-boot migration
        wifi_saved_load();
    }
    if (!ssid || !ssid[0])
        return false;
    wifi_saved_t n = {0};
    snprintf(n.ssid, sizeof(n.ssid), "%s", ssid);
    snprintf(n.passwd, sizeof(n.passwd), "%s", passwd ? passwd : "");
    int found = wifi_saved_find(ssid);
    if (security == WIFI_SEC_AUTO && found >= 0)
        security = saved[found].security;
    // A key the network can't take (e.g. the password keyboard was closed
    // empty) is not saved.
    if (!wifi_key_valid(security, n.passwd))
        return false;
    n.security = security;

    // Drop the old copy (or the oldest network when the list is full),
    // then put this one on top.
    int remove = found >= 0 ? found : (saved_count == WIFI_SAVED_MAX ? WIFI_SAVED_MAX - 1 : -1);
    if (remove >= 0) {
        memmove(&saved[remove], &saved[remove + 1], (size_t)(saved_count - remove - 1) * sizeof(saved[0]));
        saved_count--;
    }
    memmove(&saved[1], &saved[0], (size_t)saved_count * sizeof(saved[0]));
    saved[0] = n;
    saved_count++;
    saved_store();
    return true;
}

void wifi_saved_forget(int index) {
    saved_ensure_loaded();
    if (index < 0 || index >= saved_count)
        return;
    char ssid[WIFI_SSID_MAX];
    snprintf(ssid, sizeof(ssid), "%s", saved[index].ssid);
    memmove(&saved[index], &saved[index + 1], (size_t)(saved_count - index - 1) * sizeof(saved[0]));
    saved_count--;
    saved_store();
    supplicant_forget(ssid); // also drop it from a running Join Wi-Fi
}

// wpa_supplicant reads a quoted string up to the last quote on the line,
// so only line breaks need keeping out.
static void write_quoted(FILE *fp, const char *s) {
    fputc('"', fp);
    for (; *s; s++) {
        if (*s != '\n' && *s != '\r')
            fputc(*s, fp);
    }
    fputc('"', fp);
}

static bool is_hex_string(const char *s, size_t len) {
    if (strlen(s) != len)
        return false;
    for (; *s; s++) {
        if (hex_digit(*s) < 0)
            return false;
    }
    return true;
}

void wifi_write_wpa_conf(FILE *fp) {
    saved_ensure_loaded();
    char hex[2 * WIFI_SSID_MAX + 1];
    for (int i = 0; i < saved_count; i++) {
        const wifi_saved_t *n = &saved[i];
        wifi_security_t sec = n->security;
        if (sec == WIFI_SEC_AUTO)
            sec = n->passwd[0] ? WIFI_SEC_WPA : WIFI_SEC_OPEN;

        // wpa_supplicant rejects the whole file over one bad key, so a
        // network whose key it would refuse is left out instead.
        if (!wifi_key_valid(n->security, n->passwd))
            continue;
        const size_t plen = strlen(n->passwd);

        hex_encode(n->ssid, hex, sizeof(hex));
        fprintf(fp, "network={\n");
        fprintf(fp, "\tssid=%s\n", hex); // unquoted = hex: any characters work
        fprintf(fp, "\tscan_ssid=1\n");  // also finds hidden networks
        fprintf(fp, "\tpriority=%d\n", WIFI_SAVED_MAX - i);
        switch (sec) {
        case WIFI_SEC_OPEN:
            fprintf(fp, "\tkey_mgmt=NONE\n");
            break;
        case WIFI_SEC_WEP:
            fprintf(fp, "\tkey_mgmt=NONE\n\twep_key0=");
            if (is_hex_string(n->passwd, 10) || is_hex_string(n->passwd, 26))
                fprintf(fp, "%s", n->passwd);
            else
                write_quoted(fp, n->passwd);
            fprintf(fp, "\n\twep_tx_keyidx=0\n");
            break;
        default:
            // WPA-PSK covers WPA, WPA2 and WPA3 transition networks. SAE
            // is not listed: an older wpa_supplicant without it would
            // reject the whole file.
            fprintf(fp, "\tkey_mgmt=WPA-PSK\n\tpsk=");
            if (plen == 64)
                fprintf(fp, "%s", n->passwd); // raw 256-bit key in hex
            else
                write_quoted(fp, n->passwd);
            fprintf(fp, "\n");
            break;
        }
        fprintf(fp, "}\n");
    }
}

const char *wifi_security_name(wifi_security_t security) {
    switch (security) {
    case WIFI_SEC_OPEN: return "Open";
    case WIFI_SEC_WEP: return "WEP";
    case WIFI_SEC_WPA: return "WPA2";
    case WIFI_SEC_SAE: return "WPA3";
    case WIFI_SEC_EAP: return "Enterprise";
    default: return "";
    }
}

/* ------------------------------------------------------------------ */
/* Scanning                                                            */
/* ------------------------------------------------------------------ */

static pthread_mutex_t scan_lock = PTHREAD_MUTEX_INITIALIZER;
static wifi_scan_state_t scan_state = WIFI_SCAN_IDLE;
static const char *scan_err = "";
static wifi_scan_entry_t scan_list[WIFI_SCAN_MAX];
static int scan_count = 0;
static bool scan_started_radio = false;  // guarded by scan_lock
static bool scan_release_pending = false; // release asked while a scan ran

static void radio_down_if_unused(bool wait);

static void scan_finish(wifi_scan_state_t state, const char *error) {
    pthread_mutex_lock(&scan_lock);
    bool release = scan_release_pending;
    scan_release_pending = false;
    pthread_mutex_unlock(&scan_lock);
    // The picker closed while this scan ran. Take the radio down before the
    // scan counts as finished, so a deferred Apply starts after it.
    if (release)
        radio_down_if_unused(true);
    pthread_mutex_lock(&scan_lock);
    scan_state = state;
    scan_err = error ? error : "";
    pthread_mutex_unlock(&scan_lock);
}

static wifi_security_t security_from_flags(const char *flags) {
    if (strstr(flags, "EAP"))
        return WIFI_SEC_EAP;
    if (strstr(flags, "PSK"))
        return WIFI_SEC_WPA; // includes WPA3 transition (PSK+SAE)
    if (strstr(flags, "SAE"))
        return WIFI_SEC_SAE;
    if (strstr(flags, "WEP"))
        return WIFI_SEC_WEP;
    return WIFI_SEC_OPEN;
}

// wpa_supplicant prints SSIDs with \xNN, \\ and \" escapes.
static void ssid_unescape(const char *in, char *out, size_t size) {
    size_t o = 0;
    while (*in && o + 1 < size) {
        if (in[0] == '\\' && in[1] == 'x' && hex_digit(in[2]) >= 0 && hex_digit(in[3]) >= 0) {
            out[o++] = (char)(hex_digit(in[2]) * 16 + hex_digit(in[3]));
            in += 4;
        } else if (in[0] == '\\' && in[1]) {
            out[o++] = in[1];
            in += 2;
        } else {
            out[o++] = *in++;
        }
    }
    out[o] = 0;
}

static int entry_cmp(const void *a, const void *b) {
    return ((const wifi_scan_entry_t *)b)->signal - ((const wifi_scan_entry_t *)a)->signal;
}

// Parse "bssid / frequency / signal level / flags / ssid" lines.
static void parse_scan_results(char *text) {
    wifi_scan_entry_t list[WIFI_SCAN_MAX];
    int count = 0;
    char *save = NULL;
    char *line = strtok_r(text, "\n", &save);
    if (line && strncmp(line, "bssid", 5) == 0)
        line = strtok_r(NULL, "\n", &save);
    for (; line; line = strtok_r(NULL, "\n", &save)) {
        char *fields[5] = {0};
        char *p = line;
        for (int f = 0; f < 5 && p; f++) {
            fields[f] = p;
            p = f < 4 ? strchr(p, '\t') : NULL;
            if (p)
                *p++ = 0;
        }
        if (!fields[4] || !fields[4][0])
            continue; // hidden network: no name to show
        wifi_scan_entry_t e = {0};
        ssid_unescape(fields[4], e.ssid, sizeof(e.ssid));
        e.freq = atoi(fields[1]);
        e.signal = atoi(fields[2]);
        e.security = security_from_flags(fields[3]);

        int same = -1;
        for (int i = 0; i < count; i++) {
            if (strcmp(list[i].ssid, e.ssid) == 0)
                same = i;
        }
        if (same >= 0) {
            if (e.signal > list[same].signal)
                list[same] = e;
        } else if (count < WIFI_SCAN_MAX) {
            list[count++] = e;
        }
    }
    qsort(list, (size_t)count, sizeof(list[0]), entry_cmp);

    pthread_mutex_lock(&scan_lock);
    memcpy(scan_list, list, (size_t)count * sizeof(list[0]));
    scan_count = count;
    pthread_mutex_unlock(&scan_lock);
}

#if defined(EMULATOR_BUILD) || defined(_WIN32)

// The simulator has no radio: show a fixed list so the picker can be tried.
static void *scan_thread(void *arg) {
    (void)arg;
    usleep(800 * 1000);
    char text[] = "bssid / frequency / signal level / flags / ssid\n"
                  "aa:bb:cc:00:00:01\t2437\t-48\t[WPA2-PSK-CCMP][ESS]\tHome Wi-Fi\n"
                  "aa:bb:cc:00:00:02\t2412\t-63\t[WPA2-PSK-CCMP][SAE-CCMP][ESS]\tField Hotspot\n"
                  "aa:bb:cc:00:00:03\t2462\t-71\t[ESS]\tCafe Free Wi-Fi\n"
                  "aa:bb:cc:00:00:04\t2437\t-80\t[WPA2-EAP-CCMP][ESS]\tOffice\n"
                  "aa:bb:cc:00:00:05\t2412\t-85\t[SAE-CCMP][ESS]\tNeighbour \\xe2\\x9c\\x88\n";
    parse_scan_results(text);
    scan_finish(WIFI_SCAN_DONE, NULL);
    return NULL;
}

static void radio_down_if_unused(bool wait) { (void)wait; }
void wifi_scan_release(void) {}
static void supplicant_forget(const char *ssid) { (void)ssid; }

#else

static bool process_running(const char *name) {
    DIR *d = opendir("/proc");
    if (!d)
        return false;
    bool found = false;
    struct dirent *e;
    while (!found && (e = readdir(d))) {
        if (!isdigit((unsigned char)e->d_name[0]))
            continue;
        char path[64], comm[32] = "";
        snprintf(path, sizeof(path), "/proc/%s/comm", e->d_name);
        FILE *fp = fopen(path, "r");
        if (fp) {
            if (fgets(comm, sizeof(comm), fp))
                comm[strcspn(comm, "\n")] = 0;
            fclose(fp);
        }
        found = strcmp(comm, name) == 0;
    }
    closedir(d);
    return found;
}

static bool ctrl_socket_exists(void) {
    struct stat st;
    return stat(WPA_CTRL_PATH, &st) == 0 && S_ISSOCK(st.st_mode);
}

// One request/response on wpa_supplicant's control socket.
static int wpa_request(const char *cmd, char *reply, size_t size, int timeout_s) {
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (fd < 0)
        return -1;
    struct sockaddr_un local = {0}, dest = {0};
    local.sun_family = AF_UNIX;
    // One path per request: the scan thread and the UI (forget) can talk to
    // wpa_supplicant at the same time, and a shared path misroutes replies.
    static atomic_uint seq = 0;
    snprintf(local.sun_path, sizeof(local.sun_path), "/tmp/hdz_wpa_%d_%u", (int)getpid(),
             atomic_fetch_add(&seq, 1));
    unlink(local.sun_path);
    dest.sun_family = AF_UNIX;
    snprintf(dest.sun_path, sizeof(dest.sun_path), "%s", WPA_CTRL_PATH);
    int n = -1;
    if (bind(fd, (struct sockaddr *)&local, sizeof(local)) == 0 &&
        connect(fd, (struct sockaddr *)&dest, sizeof(dest)) == 0) {
        struct timeval tv = {timeout_s, 0};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        if (send(fd, cmd, strlen(cmd), 0) >= 0) {
            n = (int)recv(fd, reply, size - 1, 0);
            if (n >= 0)
                reply[n] = 0;
        }
    }
    close(fd);
    unlink(local.sun_path);
    return n;
}

// Start a scan-only wpa_supplicant when Wi-Fi is off.
static bool radio_up_for_scan(void) {
    FILE *fp = fopen(WPA_SCAN_CFG, "w");
    if (!fp)
        return false;
    fprintf(fp, "ctrl_interface=" WPA_CTRL_DIR "\n");
    fclose(fp);
    pthread_mutex_lock(&scan_lock);
    scan_started_radio = true;
    pthread_mutex_unlock(&scan_lock);
    system_exec("grep -q '^xradio_wlan' /proc/modules || { "
                "insmod /mnt/app/ko/xradio_mac.ko; "
                "insmod /mnt/app/ko/xradio_core.ko; "
                "insmod /mnt/app/ko/xradio_wlan.ko; }; "
                "for i in 1 2 3 4 5 6 7 8 9 10; do [ -e /sys/class/net/wlan0 ] && break; sleep 0.3; done; "
                "ifconfig wlan0 up; mkdir -p /var/log; "
                "wpa_supplicant -B -Dnl80211 -iwlan0 -c" WPA_SCAN_CFG);
    for (int i = 0; i < 30 && !ctrl_socket_exists(); i++)
        usleep(100 * 1000);
    return ctrl_socket_exists();
}

static void *scan_thread(void *arg) {
    (void)arg;
    char reply[8192];

    if (!ctrl_socket_exists()) {
        if (process_running("hostapd")) {
            scan_finish(WIFI_SCAN_FAILED, "The hotspot is on. Apply Join Wi-Fi first to scan.");
            return NULL;
        }
        if (!radio_up_for_scan()) {
            scan_finish(WIFI_SCAN_FAILED, "Wi-Fi radio did not start");
            return NULL;
        }
    }

    // A fresh scan takes 2-4 s on 2.4 GHz. FAIL-BUSY means one is running.
    int n = wpa_request("SCAN", reply, sizeof(reply), 3);
    if (n < 0) {
        scan_finish(WIFI_SCAN_FAILED, "Wi-Fi did not answer");
        return NULL;
    }
    sleep(4);
    n = wpa_request("SCAN_RESULTS", reply, sizeof(reply), 3);
    if (n <= 0) {
        scan_finish(WIFI_SCAN_FAILED, "No scan results");
        return NULL;
    }
    parse_scan_results(reply);
    scan_finish(WIFI_SCAN_DONE, NULL);
    return NULL;
}

static void radio_down_if_unused(bool wait) {
    pthread_mutex_lock(&scan_lock);
    bool started = scan_started_radio;
    scan_started_radio = false;
    pthread_mutex_unlock(&scan_lock);
    if (started && !g_setting.wifi.enable) {
        // Same teardown as turning Wi-Fi off; it sleeps, so run it detached.
        system_exec(wait ? WIFI_OFF " > /dev/null 2>&1" : WIFI_OFF " > /dev/null 2>&1 &");
    }
}

void wifi_scan_release(void) {
    pthread_mutex_lock(&scan_lock);
    if (scan_state == WIFI_SCAN_RUNNING) {
        // The scan thread may still be starting the radio: it takes it
        // down when it finishes.
        scan_release_pending = true;
        pthread_mutex_unlock(&scan_lock);
        return;
    }
    pthread_mutex_unlock(&scan_lock);
    radio_down_if_unused(false);
}

// Remove a forgotten network from a running wpa_supplicant, so it can't
// be joined again before the next Apply or reboot rewrites the config.
static void supplicant_forget(const char *ssid) {
    if (!ctrl_socket_exists())
        return;
    char reply[4096];
    if (wpa_request("LIST_NETWORKS", reply, sizeof(reply), 2) <= 0)
        return;
    // "network id / ssid / bssid / flags" header, then "id\tssid\t..." lines.
    for (char *line = strtok(reply, "\n"); line; line = strtok(NULL, "\n")) {
        char *tab = strchr(line, '\t');
        if (!tab || !isdigit((unsigned char)line[0]))
            continue;
        *tab = 0;
        char *ssid_field = tab + 1;
        char *end = strchr(ssid_field, '\t');
        if (end)
            *end = 0;
        char name[WIFI_SSID_MAX];
        ssid_unescape(ssid_field, name, sizeof(name));
        if (strcmp(name, ssid) == 0) {
            char cmd[32], ok[64];
            snprintf(cmd, sizeof(cmd), "REMOVE_NETWORK %d", atoi(line));
            wpa_request(cmd, ok, sizeof(ok), 2);
        }
    }
}

#endif

void wifi_scan_start(void) {
    pthread_mutex_lock(&scan_lock);
    if (scan_state == WIFI_SCAN_RUNNING) {
        pthread_mutex_unlock(&scan_lock);
        return;
    }
    scan_state = WIFI_SCAN_RUNNING;
    scan_err = "";
    scan_release_pending = false;
    pthread_mutex_unlock(&scan_lock);

    pthread_t tid;
    if (pthread_create(&tid, NULL, scan_thread, NULL) == 0)
        pthread_detach(tid);
    else
        scan_finish(WIFI_SCAN_FAILED, "Could not start the scan");
}

wifi_scan_state_t wifi_scan_state(void) {
    pthread_mutex_lock(&scan_lock);
    wifi_scan_state_t s = scan_state;
    pthread_mutex_unlock(&scan_lock);
    return s;
}

const char *wifi_scan_error(void) {
    return scan_err;
}

int wifi_scan_results(wifi_scan_entry_t *out, int max) {
    pthread_mutex_lock(&scan_lock);
    int n = scan_count < max ? scan_count : max;
    memcpy(out, scan_list, (size_t)n * sizeof(out[0]));
    pthread_mutex_unlock(&scan_lock);
    return n;
}
