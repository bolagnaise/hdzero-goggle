#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#
# Build the ExpressLRS Backpack firmware for the goggles' built-in ESP32 and
# stage it in mkapp/app/backpack/, so "Update ESP32" on the Firmware page can
# flash it without files on the SD card. ExpressLRS Backpack is GPL-3.0
# (https://github.com/ExpressLRS/Backpack); see LICENSING.md.
#
# Usage: scripts/build_backpack.sh [tag]   (default: the pinned release below)
set -euo pipefail

BACKPACK_TAG="${1:-1.5.9}"
BACKPACK_ENV="HDZero_Goggle_ESP32_Backpack_via_UART"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="$ROOT_DIR/mkapp/app/backpack"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

command -v pio >/dev/null 2>&1 || python3 -m pip install --user --quiet platformio
export PATH="$HOME/.local/bin:$PATH"

git clone --quiet --depth 1 --branch "$BACKPACK_TAG" https://github.com/ExpressLRS/Backpack.git "$WORK_DIR/Backpack"
PROJECT_DIR="$(dirname "$(find "$WORK_DIR/Backpack" -maxdepth 2 -name platformio.ini | head -1)")"

# Our patches on top of the release (see scripts/backpack/*.patch).
for patch in "$ROOT_DIR"/scripts/backpack/*.patch; do
    [ -e "$patch" ] || continue
    echo "Applying $(basename "$patch")"
    git -C "$WORK_DIR/Backpack" apply "$patch"
done

# The version the patched build reports (0003). The Firmware page compares it
# with what the ESP32 answers, so both must come from the same place.
VERSION="$(sed -n 's/^HDZERO_CUSTOM_VERSION = "\(.*\)"$/\1/p' "$PROJECT_DIR/python/elrs_helpers.py")"
case "$VERSION" in
    "$BACKPACK_TAG"-*) ;;
    *) echo "Backpack version '$VERSION' doesn't match tag $BACKPACK_TAG: update scripts/backpack/0003-*.patch" >&2; exit 1 ;;
esac
[ "${#VERSION}" -le 31 ] || { echo "Backpack version '$VERSION' is too long for the goggles (31 max)" >&2; exit 1; }

(cd "$PROJECT_DIR" && pio run -e "$BACKPACK_ENV")

BUILD_DIR="$PROJECT_DIR/.pio/build/$BACKPACK_ENV"
BOOT_APP0="$(find "$HOME/.platformio/packages" -path '*framework-arduinoespressif32*' -name boot_app0.bin | head -1)"

grep -aqF "$VERSION" "$BUILD_DIR/firmware.bin" || { echo "firmware.bin doesn't report $VERSION" >&2; exit 1; }

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"
cp "$BUILD_DIR/firmware.bin" "$BUILD_DIR/bootloader.bin" "$BUILD_DIR/partitions.bin" "$OUT_DIR/"
cp "$BOOT_APP0" "$OUT_DIR/boot_app0.bin"
echo "$VERSION" > "$OUT_DIR/version"
ls -l "$OUT_DIR"
