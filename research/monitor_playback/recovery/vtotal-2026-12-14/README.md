# Recorder vertical-total test, 14 December 2026

Installed on the recorder over the pulse observer (sectors 0x000000, 0x070000,
0x080000; `install_vtotal.py --undo` restores the observer). The FPGA ran probe F.
During the observer's playback hold, 44 steps before the end it writes 40 to the
parallel-RGB vertical blanking register `0x1F2C444C` (30 at boot, 720 + 30 = 750
lines). With 14 steps left, or on an early exit, it writes 30 back.
[verify_vtotal.py](verify_vtotal.py) covers seven emulated cases.

## Result

[sd-PB.BIN](sd-PB.BIN) records 117 onward hold three runs:

1. The last boot of the un-mute build, which ran just before this image was
   written. The black-background byte read **0** after the write, unlike the
   first un-mute run, where it stayed 2. The log ends at snapshot 3, and that
   boot had no capture or screen report.
2. and 3. Two boots of this image. The register read 30, then **40** after the write,
   then 30 after the restore. The playback hold completed.

The probe F capture during this image ([capture-playback-20261214.json](capture-playback-20261214.json))
stayed at 1,237,500 L5 clocks per D3 period, with signature 5696, in every 5 s slice.
A 760-line raster would give 1,254,000.

The recorder's timing register took the new value, but the raster at the FPGA did not
change. Either the 720p60 raster reaching the FPGA is not the recorder's, or the
timing generator applies register changes only on a separate update or commit,
which the test did not issue.
