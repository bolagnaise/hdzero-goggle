# CLAUDE.md

Same rules as [AGENTS.md](AGENTS.md).

## Licence (read first)

- This repository is **GPL-3.0-or-later** as a combined work. See
  [LICENSING.md](LICENSING.md) and [LICENSE-GPL-3.0](LICENSE-GPL-3.0).
- Upstream HDZero code stays **MIT** ([LICENSE](LICENSE)). Keep its notices,
  and never add GPL headers to purely upstream files.
- Every **new** file you create must start with:
  `SPDX-License-Identifier: GPL-3.0-or-later` (in the file's comment style).
- Never remove, shorten or weaken any licence or copyright notice.
- Code copied or derived from this repository is a derivative of GPL-3.0
  work: anyone distributing it must publish the source under GPL-3.0.

## Build

Firmware builds run in GitHub Actions on every push (Goggle, Goggle 2,
BoxPro and the SDL emulator). Locally, `setup.sh` installs the toolchain.
