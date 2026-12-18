// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 *  OSD file: saves the flight controller OSD of each DVR clip as a separate
 *  file next to it, with the same base name (hdz_0001.mp4 -> hdz_0001.osd).
 *
 *  The file uses the Walksnail Avatar .osd layout, so existing overlay tools
 *  (walksnail-osd-tool, hd_fpv_video_tool) can render a clean OSD onto the
 *  video afterwards:
 *    header: 40 bytes, the first 4 are the FC type ("BTFL", "INAV", ...)
 *    frame:  uint32 milliseconds since the clip started (little endian),
 *            then 53 x 20 uint16 glyph indices, row by row (0x20 = blank).
 *  The goggles' 50 x 18 grid is placed one cell in from the top left.
 *
 *  Controlled by [record] osd_file in setting.ini (Record Options > Record OSD).
 */

// Start the writer thread (once, at boot).
void osd_file_start(void);

// Count an OSD change, so the writer only stores frames that differ.
void osd_file_note_update(void);

#ifdef __cplusplus
}
#endif
