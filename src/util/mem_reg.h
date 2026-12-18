// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#pragma once

#include <stdint.h>

// Write a 32-bit SoC register directly through /dev/mem, the same thing the
// `aww` tool does but without starting a shell (~15-25 ms each). Falls back
// to running `aww` if /dev/mem is unavailable (e.g. the emulator).
void hw_reg_write(uint32_t addr, uint32_t val);
