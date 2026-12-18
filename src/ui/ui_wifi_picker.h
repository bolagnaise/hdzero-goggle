// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "core/wifi_networks.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Join Wi-Fi network picker on the goggles (Wi-Fi page > SSID).
 *
 *  Lists nearby networks (strongest first) and saved ones. Scroll to move,
 *  click to choose. Func button: click on a saved network to forget it
 *  (click again to confirm); hold to close the list.
 */

typedef enum {
    WIFI_PICK_SAVED = 0, // saved network: SSID and password are known
    WIFI_PICK_NEW,       // new network: password still needed (unless open)
    WIFI_PICK_HIDDEN,    // type the name of a hidden network
    WIFI_PICK_CANCEL,
} wifi_pick_kind_t;

typedef struct {
    wifi_pick_kind_t kind;
    char ssid[WIFI_SSID_MAX];
    char passwd[WIFI_PASSWD_MAX];
    wifi_security_t security;
} wifi_pick_t;

void wifi_picker_open(void);
void wifi_picker_close(void);
bool wifi_picker_active(void);
void wifi_picker_roller(uint8_t key);
// Returns true when the picker closed with a choice in *pick.
bool wifi_picker_click(wifi_pick_t *pick);
// Returns true when the picker closed (hold = cancel).
bool wifi_picker_right_button(bool is_short);

#ifdef __cplusplus
}
#endif
