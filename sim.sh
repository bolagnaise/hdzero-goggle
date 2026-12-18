#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
# Live GUI simulator: builds the Goggle 2 SDL emulator, runs it, and
# rebuilds + relaunches whenever a source file under src/ changes.
# Keys: w/s = wheel, d = wheel press (hold = long press), l = right button.
# Scripted: write keys to build_emu/sim_keys (p = snapshot to build_emu/snap.bmp).
cd "$(dirname "$0")"
BUILD=build_emu
mkdir -p "$BUILD"
[ -f "$BUILD/Makefile" ] || cmake -S . -B "$BUILD" -DEMULATOR_BUILD=ON -DCMAKE_BUILD_TYPE=Debug \
  -DHDZ_GOGGLE=OFF -DHDZ_BOXPRO=OFF -DHDZ_GOGGLE2=ON >/dev/null

stamp() { find src lib/lvgl/lv_conf.h -type f \( -name '*.c' -o -name '*.h' \) -exec stat -f '%m %N' {} + | md5; }

PID=""
launch() {
  [ -n "$PID" ] && kill "$PID" 2>/dev/null && wait "$PID" 2>/dev/null
  if make -C "$BUILD" -j10 2>&1 | grep -E "error|Error" ; then
    echo "[sim] build failed, keeping last version closed until fixed"; PID=""; return
  fi
  (cd "$BUILD" && exec ./HDZGOGGLE >/dev/null 2>&1) &
  PID=$!
  echo "[sim] running ($(date +%T))"
}

trap '[ -n "$PID" ] && kill $PID; exit' INT TERM
LAST=$(stamp); launch
while true; do
  sleep 1
  # the emulator exits with 42 when the colour theme changes: relaunch it
  if [ -n "$PID" ] && ! kill -0 "$PID" 2>/dev/null; then
    wait "$PID"; RC=$?; PID=""
    [ "$RC" = 42 ] && { echo "[sim] theme changed, relaunching"; launch; }
  fi
  NOW=$(stamp)
  if [ "$NOW" != "$LAST" ]; then LAST=$NOW; echo "[sim] change detected, rebuilding"; launch; fi
done
