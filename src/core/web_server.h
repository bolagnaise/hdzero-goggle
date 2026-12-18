// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  Phone web app: a small HTTP server on the goggles' Wi-Fi.
 *
 *  Open http://<goggle address>/ on a phone joined to the goggles' Wi-Fi
 *  (or the same network in client mode) to browse, play, download, star and
 *  delete DVR clips, and to change the Record Options.
 *
 *    GET  /                     the web app (files from <app>/web/)
 *    GET  /api/status           firmware version, recording state, free space
 *    GET  /api/clips            clips in DCIM/100HDZRO with sizes and markers
 *    GET  /media/<file>[?dl=1]  any file in the DVR folder, with Range support
 *    GET  /hls/<clip.ts>.m3u8   HLS byte-range playlist, so .ts clips play in
 *                               the phone browser without converting them
 *    POST /api/clip/star|unstar|delete   name=<clip file>
 *    GET  /api/settings, POST /api/settings  key=value
 *    POST /api/login            pin=<6 digits>; sets the hdz_auth cookie
 *    GET  /api/theme            custom theme colours, name, logo state
 *    POST /api/theme[?apply=1]  body: theme.ini from the web theme editor
 *    GET  /api/logo, POST /api/logo   body: PNG (max 512 KB) -> SD logo.png
 *
 *  Everything but the page itself, its static files and /api/login needs
 *  the hdz_auth cookie, which the phone gets by entering the PIN shown on the
 *  goggles' Wi-Fi page (stored in setting.ini [web] pin/token; delete both
 *  to make a new PIN and sign every phone out). POSTs must carry
 *  "X-HDZ: 1" and come from the page's own origin, so other web pages can't
 *  make changes through the phone's browser.
 *
 *  Runs at low priority with a few connections at most, never touches a
 *  clip that is still being recorded, and slows transfers to 2 MB/s while
 *  recording so the recorder keeps the SD card. Turn it off with
 *  [wifi] web_app=0 in setting.ini.
 */

// Start the server thread (once, at boot). It listens on port 80
// (8080 in the emulator); without Wi-Fi there is no interface to reach it.
void web_server_start(void);

// The 6-digit PIN a phone enters once to use the web app ("" if the web app
// is off). Shown on the Wi-Fi page.
const char *web_server_pin(void);

#ifdef __cplusplus
}
#endif
