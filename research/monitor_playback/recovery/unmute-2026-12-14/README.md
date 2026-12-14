# Recorder un-mute diagnostic, 14 December 2026

Installed on the recorder (sectors 0x000000, 0x070000, 0x080000) over the
pulse observer; `install_unmute.py --undo` restores the observer. The FPGA
ran timing probe F (0x3C); the receiver was untouched.

The image keeps the observer's 64 × delay(500) hold after a successful
playback request. From the 21st step on it writes 0 to the MVOP
black-background byte `0x1F2C1E48`, and it logs ten display-stage values at
five points to `SD:\PB.BIN` (stages `0xD000 + 16·snapshot + field`, listed in
[build-report.json](build-report.json)). [verify_unmute.py](verify_unmute.py)
runs the emitted code under Unicorn in six cases.

## Result

Playback boot with the transmitter off and `VID_0001.TS` on the card. The operator saw
an unchanged grey screen.

| Snapshot (steps left) | 64 | 44 before | 44 after write | 24 | 0 |
| --- | --- | --- | --- | --- | --- |
| Black-background byte | 2 | 2 | **2** | 2 | 2 |
| MVOP init / enabled / black shadow | 1/1/1 | 1/1/1 | 1/1/1 | 1/1/1 | 1/1/1 |
| DISP component state | 0 | 0 | 0 | 0 | 0 |
| MVOP Y base (low, high) | 0xB800, 0x35 | same | same | same | same |
| PIP1 state / output link | 2 / 0 | same | same | same | same |

- The hold ran its full window in playback mode `0x40`.
- The mute byte read back 2 right after each write of 0, so the write did not
  take. The block may be unclocked, or held by hardware.
- DISP was stopped and the MVOP frame address never moved, so decoded frames stop at PIP1.
- The probe F capture ([capture-playback-20261214.json](capture-playback-20261214.json))
  showed the same 720p60 black word and signature 5696 throughout, identical
  to the no-RF, no-card control.

The run confirms that the recorder's display stage is stopped and muted in
playback. Because the un-mute did not take, it does not show whether the
recorder's output is what reaches the LCD.
