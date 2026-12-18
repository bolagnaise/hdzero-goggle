#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 bolagnaise. Part of the custom firmware additions; see README.
# Safely eject the SD card while the goggles stay powered on.
# Stops the recorder and SD status helper (both keep files open on the card),
# flushes everything to the card, unmounts it, then restarts both helpers so
# a newly inserted card is picked up as usual.

source /mnt/app/app/record/record-env.sh
/mnt/app/app/record/gogglecmd -rec quit
/mnt/app/app/record/gogglecmd -sds quit
sleep 2

sync
RESULT=1
for i in 1 2 3 4 5; do
    if umount /mnt/extsd; then
        RESULT=0
        break
    fi
    sync
    sleep 1
done
echo "eject result: $RESULT"
echo $RESULT > /tmp/eject.result

/mnt/app/app/record/record &
/mnt/app/app/record/sdstat &
