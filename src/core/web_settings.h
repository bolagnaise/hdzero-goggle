// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdbool.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Settings the phone web app may change (core/web_server.c).
 *  Both calls must be made with lvgl_mutex held: they read and write
 *  g_setting and refresh the goggle menu that shows the same values.
 */

// Write the settings as a JSON array into out. Returns the length written,
// or -1 if out was too small.
int web_settings_json(char *out, size_t size);

// Set one setting by key. Returns false for an unknown key or a value out
// of range.
bool web_settings_set(const char *key, int value);

#ifdef __cplusplus
}
#endif
