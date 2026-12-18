#!/bin/sh

source /mnt/app/app/record/record-env.sh
/mnt/app/app/record/gogglecmd -rec quit
/mnt/app/app/record/gogglecmd -sds quit
# Wait for the old recorder and sdstat to exit: a new one started while the
# old one is alive quits as "already running" and leaves DVR without a recorder.
n=0
while pidof record >/dev/null || pidof sdstat >/dev/null; do
    [ "$n" -lt 15 ] || break
    sleep 1
    n=$((n + 1))
done

# Poll umount instead of a single try: it succeeds as soon as nothing holds
# the card (usually well under a second), with a 5 s cap.
echo "Umounting SD Card"
UMOUNTED=0
i=0
while [ $i -lt 50 ]; do
    if umount /mnt/extsd 2> /dev/null; then
        UMOUNTED=1
        break
    fi
    usleep 100000
    i=$((i + 1))
done

BLKDEV=/dev/mmcblk0p1
if [ ! -b "$BLKDEV" ]; then
    BLKDEV=/dev/mmcblk0
fi

rm -f /tmp/fsck.result
if [ "$UMOUNTED" = "1" ]; then
    echo "Umounting SD Card: SUCCESS"
    /bin/fsck.fat -y "$BLKDEV" > /tmp/fsck.log 2>&1
    RESULT=$?
else
    # Never run fsck -y on a mounted card: that can corrupt a healthy one.
    echo "Umounting SD Card: FAILURE, check skipped"
    echo "card busy, fsck skipped" > /tmp/fsck.log
    RESULT=8
fi
echo "fsck result: $RESULT" >> /tmp/fsck.log
echo $RESULT > /tmp/fsck.result

echo "Mounting SD Card"
mount "$BLKDEV" /mnt/extsd
if [ $? -eq 0 ]; then
    echo "Mounting SD Card: SUCCESS"
else
    echo "Mounting SD Card: FAILURE"
fi
sleep 1

/mnt/app/app/record/record &
/mnt/app/app/record/sdstat &
