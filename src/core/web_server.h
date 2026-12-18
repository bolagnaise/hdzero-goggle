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
 *
 *  Runs at low priority with a few connections at most, and never touches a
 *  clip that is still being recorded. Turn it off with [wifi] web_app=0 in
 *  setting.ini.
 */

// Start the server thread (once, at boot). It listens on port 80
// (8080 in the emulator); without Wi-Fi there is no interface to reach it.
void web_server_start(void);

#ifdef __cplusplus
}
#endif
