# Why image E reads all zeros: the probe's L5 flip-flops have no clock (2026-12-14)

Image E (0x2F) boots, but the 0xE0-0xEF bank stayed at its reset values both
idle and with live RF video (captures `capture-e-idle-20261214.json`,
`capture-e-live-rf-20261214.json`), while all 16 data pins, C2 and D3 toggled.

Offline, in the unpacked image E (and in the 18-input source):

- The stock L5 registers (C2Q `R52C46_DFFE_1`, D3Q, the data registers) reach
  L5 as `CLK0 <- R52C45_GBO0 <- R49C45_GT00 <- SPINE27 <- ... <- R31C28_F1`.
  The row branch `GBO0 = GT00` is enabled only in the rows that already hold
  L5 flip-flops (row 52 here, branch columns 41 and 45).
- The probe's 144 L5 flip-flops sit in rows 35-42 and 49. Their `GB30`
  resolves to a row branch (`R39C45_GBO0`, `R41C40_GB30`, ...) that nothing
  drives: no `GBO0 = GT00` assignment exists for those rows in either netlist.
- `fabric.py` classified a slice as L5 from the chip database's node name
  (`X../Y../GBO`) and the spine column, without checking that the row's
  branch buffer is fused on. Of 166 slices it called L5, only 2 (row 52)
  really are.
- `verify_fabric.py` used the same inference (`clock_of`), so it passed.
  The tiny probe T also had its flip-flop on an unclocked branch, so it
  tested booting, not clocking.

Consequence: no L5-domain flip-flop of the probe ever clocks, so nothing
latches. This is a probe fault, not evidence that L5 is stopped in live mode.

Fix options: (1) enable the GT00->GBO0 row branch fuses in the rows used (a
handful of clock-network pips in logic tiles, a change to the clock tree's
load); (2) place L5 logic only where a branch is already on (2 free slices,
far too few). Verification must then follow each probe CLK pin through the
unpacked netlist to `R31C28_F1`, not infer it.
