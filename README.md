<p align="center">
  <img src="docs/images/banner.png" alt="HDZero Goggles Custom Firmware" width="100%">
</p>

<p align="center">
  Custom firmware for the <b>HDZero Goggles 2</b>, the original <b>Goggles</b> and the <b>BoxPro</b>.
</p>

<p align="center">
  <a href="https://github.com/bolagnaise/hdzero-goggle/releases/latest"><img src="https://img.shields.io/github/v/release/bolagnaise/hdzero-goggle?style=for-the-badge&label=Download&color=2ea043" alt="Download the latest release"></a>
  <img src="https://img.shields.io/badge/firmware-9.7.2-222?style=for-the-badge" alt="Firmware version 9.7.2">
</p>

<p align="center">
  <a href="#install"><b>Install</b></a> ·
  <a href="#setup-videos"><b>Setup videos</b></a> ·
  <a href="#features"><b>Features</b></a> ·
  <a href="#screenshots"><b>Screenshots</b></a> ·
  <a href="#back-to-stock"><b>Back to stock</b></a> ·
  <a href="#licence-and-notices"><b>Licence</b></a>
</p>

- **Recording you can rely on.** It starts by itself, and you keep the clip if the battery comes out.
- **Your DVR on your phone.** Watch, download and delete clips over Wi-Fi.
- **OSD and telemetry files** saved next to each clip.
- **Your own look.** Themes, logos and OSD fonts, made in a [web editor](https://hdzero-theme-editor.bolagnaise.workers.dev/).
- **Faster boot**, and a clock that sets itself over Wi-Fi.

<p align="center">
  <a href="https://bolagnaise.github.io/hdzero-goggle/#feature-tour"><img src="docs/showcase/thumbnail.jpg" alt="Feature tour video (2:15)" width="640"></a><br>
  <sub><a href="https://bolagnaise.github.io/hdzero-goggle/#feature-tour">▶ Watch the feature tour (2:15)</a></sub>
</p>

## Install

1. **[Download the latest release](https://github.com/bolagnaise/hdzero-goggle/releases/latest)** and pick the file for your goggles:

   | Your goggles | File | Wi-Fi |
   |:--|:--|:--|
   | Goggles 2 | `HDZERO_GOGGLE2-….bin` | Built in |
   | Original Goggles | `HDZERO_GOGGLE-….bin` | Needs the Expansion Module V2 |
   | BoxPro | `HDZERO_BOXPRO-….bin` | BoxPro+ only |

2. Copy the `.bin` to the top level of a FAT32 SD card.
3. On the goggles, open **Firmware → Update Goggle** and pick the file. Don't
   turn the power off until it says the update is complete.
4. Click **Firmware → Update ESP32** once. The [ELRS Backpack](#elrs-backpack) is
   already inside the firmware, but updating the goggles doesn't flash it for
   you. You need it for telemetry subtitles, *Arm* recording and *Send VTX*.

You only need the `.bin` for your goggles. The backpack file on the releases page
is source code, published because of its licence.

Coming from another custom build? Go [back to stock](#back-to-stock) first.

<!-- setup-videos -->
## Setup videos

A short video for each feature. Click one to play it on the
**[setup videos page](https://bolagnaise.github.io/hdzero-goggle/)**, or read the
[written steps](docs/setup-guides.md).

<p align="center">
  <a href="https://bolagnaise.github.io/hdzero-goggle/#install-and-update"><img src="docs/videos/install-and-update.jpg" alt="Install and update (1:24)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#dial-and-buttons"><img src="docs/videos/dial-and-buttons.jpg" alt="Dial and buttons (1:00)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#channels-and-sources"><img src="docs/videos/channels-and-sources.jpg" alt="Channels and video sources (1:15)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#recording"><img src="docs/videos/recording.jpg" alt="Recording your flights (1:38)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#osd-and-telemetry-files"><img src="docs/videos/osd-and-telemetry-files.jpg" alt="OSD and telemetry files (1:18)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#playback-and-sd-card"><img src="docs/videos/playback-and-sd-card.jpg" alt="Playback and SD card (1:23)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#wifi"><img src="docs/videos/wifi.jpg" alt="Set up Wi-Fi (1:22)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#phone-app"><img src="docs/videos/phone-app.jpg" alt="Phone app and live view (1:24)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#osd"><img src="docs/videos/osd.jpg" alt="Set up the OSD (1:16)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#osd-fonts-and-layout"><img src="docs/videos/osd-fonts-and-layout.jpg" alt="OSD fonts and layout (1:10)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#themes-and-logos"><img src="docs/videos/themes-and-logos.jpg" alt="Themes and logos (1:05)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#elrs-backpack"><img src="docs/videos/elrs-backpack.jpg" alt="ELRS Backpack (1:15)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#clock"><img src="docs/videos/clock.jpg" alt="Set the clock (0:56)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#picture-and-hdmi"><img src="docs/videos/picture-and-hdmi.jpg" alt="Picture and HDMI In (1:15)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#audio"><img src="docs/videos/audio.jpg" alt="Set up audio (0:51)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#power-fans-and-sleep"><img src="docs/videos/power-fans-and-sleep.jpg" alt="Power, fans and sleep (1:00)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#race-mode"><img src="docs/videos/race-mode.jpg" alt="Race Mode (1:24)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#only-your-flights"><img src="docs/videos/only-your-flights.jpg" alt="Record only your flights (1:35)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#cut-a-clip"><img src="docs/videos/cut-a-clip.jpg" alt="Cut a clip (1:00)" width="32%"></a>
  <a href="https://bolagnaise.github.io/hdzero-goggle/#analog-filter"><img src="docs/videos/analog-filter.jpg" alt="Steadier analog picture (0:57)" width="32%"></a>
</p>
<!-- /setup-videos -->

## Features

> [!NOTE]
> Features marked 🧪 haven't been tested on real goggles yet. Tell us how they
> go in an [issue](https://github.com/bolagnaise/hdzero-goggle/issues).

### Recording

| Feature | What it does |
|:--|:--|
| **Record Mode** | *Auto* follows the video signal, *Manual* uses the button, *Arm* 🧪 follows your quad arming, and *Screen* 🧪 records the menus too. |
| **Crash recovery** | If the recorder crashes, the goggles restart it. |
| **Power-cut-safe MP4** | Pull the battery mid-flight and the clip still plays. |
| **Rolling recording** | When the card is full, the oldest clips are deleted. Starred clips are kept. |
| **Stop delay** | A short signal dropout doesn't split your clip in two. |
| **OSD files** | Each clip gets an `.osd` file for tools like [walksnail-osd-tool](https://github.com/avsaase/walksnail-osd-tool) and [hd_fpv_video_tool](https://github.com/shellixyz/hd_fpv_video_tool). |
| **Telemetry subtitles** 🧪 | Each clip gets an `.srt` file with link, battery and GPS data. Needs the bundled backpack. |

### Wi-Fi and phone

These need [goggles with Wi-Fi](#install).

| Feature | What it does |
|:--|:--|
| **Phone app** 🧪 | Open the goggles' address in your phone's browser to play, star, download and delete clips. It's protected by a PIN, with nothing to install. |
| **Live view** 🧪 | See what the goggles are showing on up to two phones. |
| **Phone Clips** 🧪 | A small copy of each clip, so playback starts quickly on your phone. |
| **Join Wi-Fi** 🧪 | Pick a network from a list. The goggles remember up to 10. |
| **Hotspot** 🧪 | Connect your phone straight to the goggles at the field. |
| **Clock sync** | The time and time zone set themselves when the goggles are online. |

### Themes and OSD

| Feature | What it does |
|:--|:--|
| **Themes** | FPV Rebels, classic HDZero, or your own colours from the [theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/). |
| **Logo** | Use a built-in logo, or your own `logo.png`. |
| **OSD fonts** | Load HDZero, Walksnail or WTFOS fonts and pick a text colour. Nothing changes on your quad. |
| **OSD layout** 🧪 | Move or hide parts of your flight controller's OSD from the phone app. |

### Goggles

| Feature | What it does |
|:--|:--|
| **Faster boot** 🧪 | The video chips start in the background. |
| **HDMI In** 🧪 | Its own picture settings, and a choice of goggle OSD. |
| **Automatic top fan** | Follows the temperature, with your setting as the minimum. |
| **Faster playback** | Clips open and close quicker, and the dial skips further the faster you turn it. |
| **SD card tools** | Eject the card safely, or delete a group of clips at once. |

### ELRS Backpack

The firmware includes ExpressLRS Backpack 1.5.9 with two additions:

- **Telemetry for the goggles.** This powers *Arm* recording and the `.srt` files.
  Turn on *Telemetry* under *Backpack* in your radio's ELRS script.
- **[bob9](https://github.com/bob9)'s race-day changes.** *Send VTX* changes the
  channel on your drone as well as the goggles, and race timers can name your clips.

Since v1.7 it calls itself **1.5.9-custom.1**, so you can tell it from the stock
1.5.9. The Firmware page shows which one is installed and whether the bundled one
is ready to install.

The source and patches are in [`backpack/`](backpack).

## Screenshots

| | |
|:--:|:--:|
| <img src="docs/images/goggle-menu.png" alt="Main menu" width="100%"> | <img src="docs/images/goggle-record.png" alt="Record Option page" width="100%"> |
| Main menu | Record Option |
| <img src="docs/images/goggle-theme.png" alt="Theme page" width="100%"> | <img src="docs/images/goggle-wifi.png" alt="Wi-Fi page with the phone app address and PIN" width="100%"> |
| Theme and logo | Wi-Fi |

<p align="center">
  <img src="docs/images/phone-app.jpg" alt="Phone app: PIN, clips, player, settings" width="100%"><br>
  <sub>The phone app. All screenshots are from the goggle simulator.</sub>
</p>

## Back to stock

To undo this firmware, or before flashing it over another custom build, put
your goggles back on stock HDZero with an SD card. It works even when the menu
doesn't.

1. Download the recovery zip for **your** goggles and unzip it. The files are
   different for each model, so don't mix them.

   | Your goggles | Download | Files inside |
   |:--|:--|:--|
   | Goggles 2 | [Recovery zip](https://github.com/bolagnaise/hdzero-goggle/releases/download/stock-recovery/Recovery-Goggles-2-Rev20250715.zip) (19 MB) | `HDZG_OS.bin`, `HDZGOGGLE_RX.bin`, `HDZGOGGLE_VA.bin` |
   | Original Goggles | [Recovery zip](https://github.com/bolagnaise/hdzero-goggle/releases/download/stock-recovery/Recovery-Original-Goggles-Rev20250319.zip) (18 MB) | `HDZG_OS.bin`, `HDZGOGGLE_RX.bin`, `HDZGOGGLE_VA.bin` |
   | BoxPro | [Recovery zip](https://github.com/bolagnaise/hdzero-goggle/releases/download/stock-recovery/Recovery-BoxPro-Rev20250715.zip) (18 MB) | `HDZB_OS.bin`, `HDZBOXPRO_RX.bin`, `HDZBOXPRO_VA.bin` |

   These are unmodified copies of HDZero's own files, with
   [checksums](https://github.com/bolagnaise/hdzero-goggle/releases/download/stock-recovery/SHA256SUMS.txt). HDZero's full packages are at
   [hd-zero.com/document](https://www.hd-zero.com/document).
2. Copy the three files to the top level of an **empty FAT32** card. Leave
   everything else off it.
3. On a Mac, run `dot_clean /Volumes/<card name>` to remove the hidden `._`
   files, then eject.
4. Unplug everything except power, insert the card, power on and **wait
   5 minutes**, then power off. It worked if the three files are gone from the
   card.

**Original Goggles that were on firmware older than 9**, or if you don't know
which version they had: these steps aren't enough. Use HDZero's
[PhoenixCard recovery](https://hdzero-docs.pages.dev/goggles-firmware-update)
instead, which needs a Windows PC.

## Bugs and help

Found a bug in this firmware? Open an
[issue](https://github.com/bolagnaise/hdzero-goggle/issues) here, not in the
official HDZero channels.

For everything else, there's the official HDZero
[Discord](https://discord.gg/kGsnEDMb2V) and
[Facebook group](https://www.facebook.com/groups/hdzero).

## Licence and notices

© 2026 bolagnaise. All rights reserved.

- **The firmware.** The releases are free to download and install on your own
  goggles. The source code isn't published.
- **HDZero.** It's built on HDZero's goggle code, which HDZero publishes under
  the MIT licence: [LICENSE-HDZERO-MIT](LICENSE-HDZERO-MIT). Thanks, HDZero.
- **ExpressLRS Backpack.** The bundled backpack is GPL-3.0. Its full source
  (the upstream tag plus our patches, including
  [bob9](https://github.com/bob9)'s race-day changes) is in
  [`backpack/`](backpack).
- **hls.js.** The phone app's video player fallback is Apache-2.0:
  [LICENSE-hls.js.txt](LICENSE-hls.js.txt).
- **No warranty.** You install it at your own risk. If something goes wrong, use
  the [recovery steps](#back-to-stock) above.

The details are in [NOTICE.md](NOTICE.md).
