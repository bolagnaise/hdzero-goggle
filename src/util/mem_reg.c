// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see LICENSING.md.
#include "mem_reg.h"

#include <stdio.h>

#ifndef EMULATOR_BUILD
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#endif

#include "util/system.h"

static int mem_reg_write(uint32_t addr, uint32_t val) {
#ifdef EMULATOR_BUILD
    (void)addr;
    (void)val;
    return -1;
#else
    const uint32_t page_size = (uint32_t)sysconf(_SC_PAGESIZE);
    const uint32_t page_base = addr & ~(page_size - 1);

    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0)
        return -1;
    volatile uint8_t *map = mmap(NULL, page_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, page_base);
    if (map == MAP_FAILED) {
        close(fd);
        return -1;
    }
    *(volatile uint32_t *)(map + (addr - page_base)) = val;
    munmap((void *)map, page_size);
    close(fd);
    return 0;
#endif
}

void hw_reg_write(uint32_t addr, uint32_t val) {
    if (mem_reg_write(addr, val) == 0)
        return;
    char buf[64];
    snprintf(buf, sizeof(buf), "aww 0x%08x 0x%08x", addr, val);
    system_exec(buf);
}
