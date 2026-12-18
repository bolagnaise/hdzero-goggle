#pragma once

#ifdef __cplusplus
extern "C" {
#endif

#include <lvgl/lvgl.h>

#include "ui/ui_main_menu.h"

#define STOP_DELAY_MAX 30
#define STOP_DELAY_STEP 5

extern page_pack_t pp_record;

// Show the current g_setting.record values in the menu (after they were
// changed elsewhere, e.g. from the phone web app). Needs lvgl_mutex.
void page_record_refresh(void);

#ifdef __cplusplus
}
#endif
