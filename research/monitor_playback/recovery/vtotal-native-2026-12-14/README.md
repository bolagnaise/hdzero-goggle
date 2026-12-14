# Recorder vertical-total test through the native panel setup, 14 December 2026

The recorder has no separate commit register for the parallel-RGB timing. The panel
setup at `0x200877B0` (also run by the DISP configure handler) reads the panel
configuration through `0x200875BC` and writes the timing registers directly. In that
configuration, `+0x40` holds the vertical blanking, which goes to `0x201E25D0` and
then to `0x1F2C444C`. With 44 steps of the playback hold left, this test sets
`+0x40` to 40 and reruns the native setup. With 14 left, or on an early exit, it
sets 30 and reruns the setup again. [verify_native.py](verify_native.py) runs the
real setup under Unicorn, with print and serial-command calls stubbed; it writes 40
and then 30 at the expected steps.

## Result

[sd-PB.BIN](sd-PB.BIN) records 272 onward: snapshot 2 shows configuration `+0x40` = 40
and `0x1F2C444C` read back as **40**. Snapshots 3 and 4 show 30 for both. The playback
hold completed.

The probe F capture ([capture-playback-20261214.json](capture-playback-20261214.json),
4,151 reads) stayed at 1,237,500 L5 clocks per D3 period, with signature 5696, in every
5 s slice. A 760-line raster would give 1,254,000. Ben saw no change on screen.

In RF AUTO playback the raster reaching the FPGA is not the recorder's parallel-RGB
output.

## AV IN

Ben switched the monitor to AV IN, with nothing plugged in, and repeated the boot.
[sd-PB-avin.BIN](sd-PB-avin.BIN) records 327 onward hold a short boot that ends at
snapshot 0, then a full run. In the full run playback started, the mode byte read
0x40, and `0x1F2C444C` read back 40 and then 30. The capture
([capture-avin-20261214.json](capture-avin-20261214.json)) stayed at 1,237,500, and
the screen stayed grey. The recorder's parallel-RGB output is not on screen in AV IN
playback either.
