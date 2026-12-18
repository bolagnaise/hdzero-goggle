// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>
#include <stdio.h>

#include "core/settings.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Join Wi-Fi networks: the saved list and the scanner behind the goggles'
 *  network picker (ui/ui_wifi_picker.c).
 *
 *  Saved networks (up to WIFI_SAVED_MAX, most recently joined first) live in
 *  setting.ini under [wifi_saved], hex-encoded so any SSID or password
 *  survives. All of them go into wpa_supplicant.conf with falling priority,
 *  so the goggles join whichever known network is in range without asking
 *  for the password again. Every network is probed by name (scan_ssid=1),
 *  so hidden networks work too.
 *
 *  Scanning talks to wpa_supplicant's control socket directly, so no
 *  wpa_cli is needed. If Wi-Fi is off, the scanner brings the radio up for
 *  the scan only (wifi_scan_release() puts it back).
 */

#define WIFI_SAVED_MAX 10
#define WIFI_SCAN_MAX  32

typedef enum {
    WIFI_SEC_AUTO = 0, // from the password: none if empty, else WPA/WPA2
    WIFI_SEC_OPEN,
    WIFI_SEC_WEP,
    WIFI_SEC_WPA,  // WPA/WPA2/WPA3-transition personal (pre-shared key)
    WIFI_SEC_SAE,  // WPA3-only personal: needs SAE in wpa_supplicant
    WIFI_SEC_EAP,  // enterprise: not supported from the goggles
} wifi_security_t;

typedef struct {
    char ssid[WIFI_SSID_MAX];
    char passwd[WIFI_PASSWD_MAX];
    wifi_security_t security;
} wifi_saved_t;

typedef struct {
    char ssid[WIFI_SSID_MAX];
    int signal;            // dBm
    int freq;              // MHz
    wifi_security_t security;
} wifi_scan_entry_t;

typedef enum {
    WIFI_SCAN_IDLE = 0,
    WIFI_SCAN_RUNNING,
    WIFI_SCAN_DONE,
    WIFI_SCAN_FAILED,
} wifi_scan_state_t;

/* Saved networks. Not thread safe: call from the UI thread. */
void wifi_saved_load(void);
int wifi_saved_count(void);
const wifi_saved_t *wifi_saved_get(int index);
int wifi_saved_find(const char *ssid);
// Move (or add) a network to the top of the list and save it.
// Returns false (and saves nothing) when the key can't work for the network.
bool wifi_saved_remember(const char *ssid, const char *passwd, wifi_security_t security);
// True when wpa_supplicant would accept this key (AUTO: WPA if any password).
bool wifi_key_valid(wifi_security_t security, const char *passwd);
void wifi_saved_forget(int index);

// Write the wpa_supplicant.conf body: every saved network, most recent
// first with the highest priority.
void wifi_write_wpa_conf(FILE *fp);

/* Scanning. wifi_scan_start() returns at once; poll wifi_scan_state(). */
void wifi_scan_start(void);
wifi_scan_state_t wifi_scan_state(void);
const char *wifi_scan_error(void);
// Copy the results (strongest first, one entry per name). Returns the count.
int wifi_scan_results(wifi_scan_entry_t *out, int max);
// Stop the radio again if the scan had to start it and Wi-Fi is still not
// in Join Wi-Fi mode.
void wifi_scan_release(void);

const char *wifi_security_name(wifi_security_t security);

#ifdef __cplusplus
}
#endif
