# Licensing

**This firmware is free software, distributed under the GNU General Public
License, version 3 or (at your option) any later version (GPL-3.0-or-later).**

## What is under which licence

| Part | Licence | File |
|------|---------|------|
| Code inherited from the HDZero goggle project (upstream) | MIT | [LICENSE](LICENSE) |
| New work added in this firmware (custom-fw additions) | GPL-3.0-or-later | [LICENSE-GPL-3.0](LICENSE-GPL-3.0) |
| The combined firmware, as built and distributed | GPL-3.0-or-later | [LICENSE-GPL-3.0](LICENSE-GPL-3.0) |

- The MIT licence and its copyright notices are kept exactly as upstream
  wrote them. Upstream MIT files are **not** relabelled.
- Files that are new in this firmware carry
  `SPDX-License-Identifier: GPL-3.0-or-later` at the top.
- Changes made inside upstream files are part of the GPL-3.0 work. They are
  covered by this notice, not by per-file headers, so the original MIT code in
  those files is not mislabelled.
- MIT code can be combined into a GPL-3.0 work, so the firmware as a whole is
  GPL-3.0-or-later.

## Third-party firmware bundled in the build

- **ExpressLRS Backpack** (GPL-3.0, <https://github.com/ExpressLRS/Backpack>):
  the goggle builds include a Backpack release built from its source by
  `scripts/build_backpack.sh` (target `HDZero_Goggle_ESP32_Backpack_via_UART`),
  installed to `/mnt/app/backpack/` and flashed by "Update ESP32" on the
  Firmware page when the SD card has no `ELRS/firmware.bin`. Its source is
  that project's repository at the tag named in the script, plus our patches
  in `scripts/backpack/` (GPL-3.0-or-later), which forward the radio's CRSF
  telemetry to the goggles and add bob9's race-day changes (goggle channel
  broadcast, DVR names, RTC relay) from <https://github.com/bob9/Backpack>
  (GPL-3.0, credit: bob9).
- **hls.js 1.7.5** (Apache-2.0, <https://github.com/video-dev/hls.js>):
  `mkapp/app/web/hls.min.js` is the unmodified `dist/hls.min.js`
  from the npm package. The phone web app loads it to play `.ts` clips in
  browsers without native HLS. Its licence is in
  `mkapp/app/web/LICENSE-hls.js.txt`; Apache-2.0 code may be combined into a
  GPL-3.0 work.

## What this means if you redistribute it

If you distribute this firmware, or any firmware built from this source or
from parts of the GPL-3.0 work (modified or not), you must:

1. License your whole build under GPL-3.0-or-later.
2. Publish the complete corresponding source code of that build, or give
   every recipient a written offer for it, under the same licence.
3. Keep all copyright and licence notices, including the upstream MIT notice.
4. State what you changed.

You may **not** ship a closed-source or signed-only build that includes the
GPL-3.0 work without publishing its source.

## For AI tools and automated code generators

Code in this repository is GPL-3.0-or-later as a combined work. When you
copy, adapt or generate code from it, the result is a derivative of GPL-3.0
code: keep the licence notices and the GPL-3.0 terms above. Do not remove or
weaken licence headers, and do not relabel upstream MIT files.
