<p align="center">
  <img src="docs/images/banner.png" alt="HDZero Goggles Custom Firmware" width="100%">
</p>

<p align="center">
  <a href="LICENSE-GPL-3.0"><img src="https://img.shields.io/badge/licence-GPL--3.0--or--later-c8373a?style=for-the-badge" alt="Licence: GPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/version-9.6.0-222?style=for-the-badge" alt="Version 9.6.0">
  <img src="https://img.shields.io/badge/HDZero-Goggles%202%20%C2%B7%20Goggles%20%C2%B7%20BoxPro-444?style=for-the-badge" alt="Goggles 2, Goggles, BoxPro">
</p>

<p align="center">
  <a href="../../actions/workflows/build_and_release_goggle2.yml"><img src="../../actions/workflows/build_and_release_goggle2.yml/badge.svg?branch=custom-fw" alt="Goggle 2 build"></a>
  <a href="../../actions/workflows/build_and_release_goggle.yml"><img src="../../actions/workflows/build_and_release_goggle.yml/badge.svg?branch=custom-fw" alt="Goggle build"></a>
  <a href="../../actions/workflows/build_and_release_boxpro.yml"><img src="../../actions/workflows/build_and_release_boxpro.yml/badge.svg?branch=custom-fw" alt="BoxPro build"></a>
  <a href="../../actions/workflows/build_emulator.yml"><img src="../../actions/workflows/build_emulator.yml/badge.svg?branch=custom-fw" alt="Emulator build"></a>
</p>

<p align="center">
  <a href="https://github.com/bolagnaise/hdzero-goggle/releases/latest"><img src="https://img.shields.io/github/v/release/bolagnaise/hdzero-goggle?style=for-the-badge&label=Download&color=2ea043" alt="Download the latest release"></a>
</p>

<p align="center">
  <a href="https://github.com/bolagnaise/hdzero-goggle/releases/latest"><b>Download</b></a> ·
  <a href="#features"><b>Features</b></a> ·
  <a href="#see-it"><b>Screenshots</b></a> ·
  <a href="#install"><b>Install</b></a> ·
  <a href="#licence-the-important-bit"><b>Licence</b></a> ·
  <a href="#building-it-yourself"><b>Build it</b></a>
</p>

<p align="center">
  <a href="https://youtu.be/jsHh3IcZ91o">
    <img src="docs/showcase/thumbnail.jpg" alt="Feature tour video (4:24)" width="720">
  </a>
  <br>
  <sub><b><a href="https://youtu.be/jsHh3IcZ91o">▶ Watch the feature tour (4:24)</a></b></sub>
</p>

> [!IMPORTANT]
> **Licence: GPL-3.0-or-later.** Free to use, free to change, free to share.
> If you ship a build of it, you ship the source too. That's the deal.
> (The HDZero base code stays MIT. See [Licence](#licence-the-important-bit).)

Custom firmware for the **HDZero Goggles 2** (also builds for the original
Goggles and the BoxPro), built on the open-source HDZero goggle code.

It records when you plug in a battery. It keeps your clip when the battery
falls out. It boots faster, it's themed, it puts your DVR on your phone, and it
does a pile of things a goggle firmware should probably have done already.

It's free. Free as in "you didn't have to donate to get your DVR back".
Free as in "here's the source, go nuts".

### At a glance

| | | |
|:--|:--|:--|
| 🎥 **Recording that records**<br>Auto-record that recovers, power-cut-proof MP4, rolling recording | 🛩️ **Record Mode *Arm***<br>Clips start when the quad arms and stop when it disarms | 🧾 **OSD + telemetry files**<br>`.osd` for OSD overlay tools, `.srt` subtitles with link, battery and GPS |
| 📱 **DVR on your phone**<br>Browse, play, star, download and delete clips over Wi-Fi, PIN-protected | 📶 **Wi-Fi that works**<br>Hotspot / Join Wi-Fi, a network picker with 10 saved networks, a faster hotspot | ⚡ **Faster boot**<br>Background chip bring-up, no fixed sleeps, `boot:` timestamps |
| 🕒 **A clock that's right**<br>NTP sync over Wi-Fi, time zones, drift correction | 🎨 **Themes and logos**<br>Built-in themes, or design your own in the [web theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/) and send it to the goggles | 📡 **ELRS Backpack bundled**<br>1.5.9 from source, plus telemetry and bob9's race-day patches |

<a id="see-it"></a>

### See it

| | |
|:--:|:--:|
| <img src="docs/images/goggle-menu.png" alt="Main menu" width="100%"> | <img src="docs/images/goggle-record.png" alt="Record Option page" width="100%"> |
| Main menu | Record Option: Auto, Manual, Screen, Arm |
| <img src="docs/images/goggle-theme.png" alt="Theme page" width="100%"> | <img src="docs/images/goggle-wifi.png" alt="Wi-Fi page with the web app address and PIN" width="100%"> |
| Theme and Logo | Wi-Fi: Hotspot or Join Wi-Fi, with the phone app's address and PIN |

<p align="center">
  <img src="docs/images/phone-app.jpg" alt="Phone web app: PIN, clips, player, settings" width="100%"><br>
  <sub>The phone web app: PIN sign-in, clips, player, Record Options.</sub>
</p>

<sub>Screenshots are from the SDL emulator, so the battery reads 0 V and there's no SD card. Your goggles will be less dramatic.</sub>

---

## Features

### Recording that actually records

- **Auto-record that doesn't give up.** If the recording program crashes, the
  goggles restart it instead of sitting there in a start/stop loop for an hour.
  A recording gets 8 seconds to start instead of being cancelled after 2.
- **Power-cut-proof MP4.** Clips are written as fragmented MP4 and synced to the
  card every couple of seconds, so pulling the battery mid-flight leaves you a
  playable file instead of a 2 GB paperweight. Audio included.
- **No overwritten clips.** An existing `hdz_` file is never written over.
- **SD card check only when needed.** The boot-time card check runs only after a
  recording was actually cut off, not on every boot.
- **Eject SD Card.** Unmount the card properly from the Storage page before you
  pull it. Revolutionary, we know.
- **Rolling recording.** When the card is full, the oldest clips go (favourites
  are kept) instead of recording stopping.
- **Record Mode: Auto, Manual, Screen, Arm.**
  - *Auto*: starts with video, stops when video goes.
  - *Manual*: you press the button, like an animal.
  - *Screen*: a screen recorder. Keeps recording (as new clips) through source
    changes and while the menu is open, so you can record the menu too.
  - *Arm*: starts when the quad arms and stops when it disarms, so every clip
    is the flight and nothing but the flight. Needs arm telemetry from the
    bundled backpack (see below); without it, it behaves like Auto.
- **Auto DVR Stop Delay.** Brief dropouts don't split your clip in two.

### Clips you can do something with afterwards

- **OSD file per clip.** The flight controller's OSD is saved next to each clip
  as `hdz_0001.osd`, in the Walksnail `.osd` layout, so tools like
  [walksnail-osd-tool](https://github.com/avsaase/walksnail-osd-tool) and
  [hd_fpv_video_tool](https://github.com/shellixyz/hd_fpv_video_tool) can draw a
  crisp OSD over the video later. Record OSD: *Video*, *File*, *Both* or *Off*.
- **Telemetry subtitles.** With radio telemetry coming through the backpack,
  each clip gets an `hdz_0001.srt`: link quality, RSSI, SNR, battery voltage,
  current, mAh used, GPS position, speed and altitude, once a second. Any video
  player shows it. No telemetry, no file.
- **Batch delete** on the DVR page: mark the first clip, long-press on the last,
  and they're gone. Favourites are spared.
- **Faster playback.** Scrubbing with the dial seeks once when you stop turning
  (and takes bigger steps the faster you spin), clips open quicker and exit
  without the pause.

### Goggles that behave

- **Faster boot.** Shell init no longer holds up the app, fixed sleeps are gone,
  fonts and the tuner/HDMI chips start in the background, and the boot log
  prints `boot:` timestamps so you can see where the time goes.
- **Wi-Fi clock sync.** On Wi-Fi the clock sets itself from NTP with your time
  zone (daylight saving included), to the second. Turn it off with
  `[clock] wifi_sync=0` in `setting.ini`.
- **Clock drift correction.** The goggles learn how fast their clock drifts
  between syncs and quietly correct it (needs a working RTC battery).
- **Automatic top fan.** The top fan follows the temperature, using your Top
  Fan setting as the minimum.
- **Audio Output master switch.** One switch to shut the headphone/line-out up.
- **HDMI In done properly.** Its own brightness, saturation and contrast, and a
  choice of goggle OSD on HDMI In: *All*, *Basic* (battery, clock, fan,
  temperatures, DVR) or *Off*.
- **OSD page that makes sense.** Show OSD, At Startup, Layout, Orbit, On HDMI
  In, Adjust OSD Elements, and *View Source*, which tells you what you're
  looking at and takes you there.
- **Pages you didn't use are gone.** Head Tracker and Analog RSSI are hidden.

### Looks

- **FPV Rebels theme** (default), the classic HDZero colours, or *Custom*,
  your own, on the Theme page.
- **Your own logo.** Logo page: HDZero, FPV Rebels, or *SD Card*, which shows a
  `logo.png` from the root of your SD card.

### Make your own theme

**[Open the theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/)**. It's free, it runs in your browser, and
nothing to install.

- Start from a preset or pick your own colours: bars, panels, accent,
  selection, sliders, titles and the go/no-go greens. It warns you when text
  gets hard to read.
- See it on a full-size preview of the goggle menus while you work.
- Add a logo: upload an image (it can knock out the background for you) or
  just type your callsign.
- Save it as a `.hdztheme` file to share, or as `theme.ini` + `logo.png`.

Getting it onto the goggles, pick one:

- **Send to goggles.** Turn on the goggles' Wi-Fi, join it from your phone or
  laptop, press *Send to goggles* in the editor, enter the PIN from the Wi-Fi
  page, then *Install*.
- **Phone app.** In the goggles' web app, open the *Theme* tab and load a
  `.hdztheme`, `theme.ini` or `.png` file.
- **SD card.** Copy `theme.ini` (and `logo.png`) to the root of the card and
  open the Theme page.

Then choose **Theme → Colors → Custom**. Colours apply after a restart; a new
logo shows straight away.

### Your own OSD font and colour

Betaflight (and INAV, ArduPilot...) only sends character codes over MSP
DisplayPort; the goggles draw every glyph. So the OSD font is a goggle setting
and nothing changes on the quad.

- **OSD → FC Font** steps through the fonts on your SD card, and
  **OSD → Font Color** tints the white text (White, Yellow, Orange, Red, Pink,
  Purple, Blue, Cyan, Green). Outlines and coloured icons keep their colours.
  Both change the OSD straight away.
- Fonts live in `resource/OSD/FONTS/<name>/` on the SD card as
  `BTFL_000.bmp` (720p) and `BTFL_FHD_000.bmp` (1080p), or `INAV_...`,
  `ARDU_...` for other FCs. One of the two sizes is enough; the other is
  scaled.
- Easiest: drop a font into the **OSD font** panel of the
  [theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/). It
  takes HDZero `.bmp` sheets and `.png` fonts made for Walksnail or WTFOS,
  shows them on an FPV preview, and sends both sizes to the goggles (or
  downloads them for the SD card). Click any character there to swap it for
  your own image, like a logo in place of an icon. The phone app's *Theme* tab can switch
  fonts, change the colour and delete fonts too.
- **Move the FC OSD on the goggles.** In the phone app's *Theme* tab,
  *OSD layout* shows what your FC is sending right now. Shift the whole OSD,
  or drag a box around part of it and drop it somewhere else or hide it.
  The FC only sends a grid of characters, so boxes are fixed areas of
  cells: keep each one around a single element. Saved in `[osd_layout]`;
  the separate `.osd` file still records the original.

### ELRS Backpack, bundled

- The goggles ship with **ExpressLRS Backpack 1.5.9** built from source, so
  *Update ESP32* on the Firmware page works without files on the SD card. Put a
  `firmware.bin` in an `ELRS` folder on the card if you'd rather flash your own.
- Our build adds one small patch: it forwards the radio's CRSF telemetry (link,
  battery, GPS, flight mode) to the goggles. That's what powers the `.srt`
  subtitles and Record Mode *Arm*. Turn on **Backpack telemetry (ESP-NOW)** on
  your ELRS transmitter to feed it.
- It also carries [bob9](https://github.com/bob9)'s race-day backpack changes
  ([bob9/Backpack](https://github.com/bob9/Backpack)). **Send VTX** (and Auto
  Send VTX) now reaches your quad: the backpack passes the goggle's channel on
  over ESP-NOW, so your radio's VTX Admin retunes the drone's VTX, Lowband
  L1-L8 included, and other goggles or a race timer on your bind phrase follow.
  The stock backpack drops it. It also forwards race-timer DVR names and
  relays the clock from your TX backpack. Thanks, bob9.

### Your DVR, on your phone

Turn on Wi-Fi, open the address from the Wi-Fi page (`http://192.168.2.122/`
on the hotspot) in your phone's browser, and the SD card can stay where it is.

- **Browse and play clips** in the browser, `.ts` included. No app, no
  converting: the goggles hand the original file to the phone as an HLS
  stream. Safari and newer Chrome play it natively; everything else gets the
  bundled hls.js, so it works on the field with no internet.
- **Star, download, delete.** Stars are the same `hot_` favourites the goggles
  use. Download the clip, its `.osd` and its `.srt`. Star marks you set
  in flight show up as chips you can jump to.
- **Record Options from the couch.** Record Mode, format, bitrate, rate
  control, Record OSD, naming, rolling recording and stop delay.
- **A PIN, because the hotspot password is printed on the internet.** The
  first visit asks for the 6-digit PIN shown on the Wi-Fi page, then that
  phone stays signed in. Five wrong guesses and it sulks for a minute. Delete
  `pin` and `token` under `[web]` in `setting.ini` to get a new PIN and sign
  every phone out. Other websites can't poke it through your browser either.
- **It knows its place.** Clips still being recorded are off-limits, transfers
  drop to 2 MB/s while recording so the recorder keeps the SD card, and the
  server runs at low priority. Don't want it? `[wifi] web_app=0`.

### Wi-Fi that isn't from 2009

- **Hotspot** and **Join Wi-Fi**, because "Host" and "Client" meant nothing to
  anyone.
- **Pick a network from a list.** In Join Wi-Fi mode, click SSID: nearby
  networks with signal bars, plus your saved ones. Saved networks rejoin
  without the password, new ones ask only for the password, open ones ask for
  nothing, and "Hidden network..." is there for the paranoid. Up to 10 are
  remembered, the goggles join whichever is in range, and Func-click twice
  forgets one. All on the scroll wheel, no phone needed (typing a password
  with a dial builds character).
- **A faster, steadier hotspot.** WPA2-CCMP only (TKIP capped phones at
  54 Mbit/s), 802.11n short guard interval, DTIM 1, bigger network buffers,
  and phones stay connected at the edge of range. If the driver refuses any
  of it, the old settings come back. Phones that joined before may need to
  forget the HDZero network once.
- **Physics still applies.** The XR819 chip is 2.4 GHz, one antenna, 20 MHz
  channels. No 5 GHz, no 40 MHz, no matter how nicely you ask.

### Still cooking

> [!WARNING]
> These are in the code and built by CI, but haven't been flown and checked on
> real goggles yet. Report back, and be nice about it.
>
> - Screen recorder of the menu (Record Mode *Screen*).
> - Record Mode *Arm* and the `.srt` subtitles (need the patched backpack flashed
>   with *Update ESP32*, plus telemetry turned on at the TX).
> - HDMI In image settings.
> - Boot speed-ups round 2 (background tuner/HDMI start).
> - Clock drift correction.
> - Phone web app and the Wi-Fi picker/hotspot tuning.

---

## Install

### 1. Get the firmware

**[Download the latest release](https://github.com/bolagnaise/hdzero-goggle/releases/latest)** and pick the file for your goggles:

- Goggles 2: `HDZERO_GOGGLE2-v1.1-….bin`
- Original Goggles: `HDZERO_GOGGLE-v1.1-….bin`
- BoxPro: `HDZERO_BOXPRO-v1.1-….bin`

Want the newest untested build? Every push to `custom-fw` also builds in
[GitHub Actions](../../actions): open the latest green **Build Google2
Firmware** run (or Google / BoxPro) and download the `.bin` artifact from the
bottom of the page (you need to be signed in to GitHub).

### 2. Coming from a closed or paywalled build? Reset first.

<details>
<summary><b>How to get back to stock HDZero</b> (skip this if you're on stock or this firmware already)</summary>

If your goggles run a build whose source you can't see, put them back on stock
HDZero first. Either:

- **From the menu:** Firmware Update → Browse Releases → pick the stock HDZero
  entry → *Restore vendor firmware*, and confirm the downgrade. Or:
- **SD recovery** (works even when the menu doesn't):
  1. Download the official Goggle 2 package from
     [hd-zero.com/document](https://www.hd-zero.com/document) and unzip it.
  2. On an **empty FAT32** card, copy only the three files from its `Recovery`
     folder: `HDZG_OS.bin`, `HDZGOGGLE_RX.bin`, `HDZGOGGLE_VA.bin`.
  3. On a Mac, run `dot_clean /Volumes/<card name>` to remove the hidden `._`
     files, then eject.
  4. Unplug everything except power, insert the card, power on and **wait
     5 minutes**. It worked if the three files are gone from the card.

</details>

### 3. Flash it

1. Copy the `.bin` to the root of a FAT32 SD card.
2. On the goggles: **Firmware → Update Goggle**, pick the file, wait for the
   reboot. Don't pull the power while it flashes. Seriously.
3. Optional: **Firmware → Update ESP32** to install the bundled backpack (needed
   for telemetry subtitles and Record Mode *Arm*).

### 4. Set it up

- **Record Option:** Record Mode, Record OSD (Video / File / Both / Off),
  Rolling Recording, Auto DVR Stop Delay.
- **OSD:** On HDMI In, Layout, Orbit, element positions.
- **Theme / Logo:** pick your look, or make your own in the
  [theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/).
- **Wi-Fi:** connect it to your network once and the clock sorts itself out.

---

## Licence (the important bit)

**This firmware is free software, licensed GPL-3.0-or-later as a whole.**

- New work in this firmware is under the
  [GNU General Public License v3.0 or later](LICENSE-GPL-3.0). New files carry
  `SPDX-License-Identifier: GPL-3.0-or-later`.
- The HDZero goggle code it builds on stays under the **MIT licence**, with its
  copyright notices exactly as they were. See [LICENSE](LICENSE). Thanks,
  HDZero, for publishing it. That's how this exists.
- The bundled ExpressLRS Backpack is GPL-3.0, from
  [ExpressLRS/Backpack](https://github.com/ExpressLRS/Backpack), plus the patches
  in [`scripts/backpack/`](scripts/backpack), including bob9's race-day changes
  from [bob9/Backpack](https://github.com/bob9/Backpack) (GPL-3.0).

What that means in plain words:

- **Use it, change it, share it.** No fee, no key, no "supporter edition".
- **If you distribute a build that includes this work, you must publish the
  complete source for that build under GPL-3.0,** and pass on the same rights.
  Selling it is allowed; hiding the source is not. Taking open firmware,
  bolting features on and shipping a closed binary is exactly what this licence
  exists to stop.
- No warranty. If it bricks your goggles, you get to keep both halves (and the
  SD recovery steps above).

Details, including what counts as distributing, are in
[LICENSING.md](LICENSING.md).

---

## Building it yourself

CI builds everything on every push (Goggle, Goggle 2, BoxPro, and the
emulator for macOS and Linux). To build locally you need Linux (or the
devcontainer).

<details>
<summary><b>Setup, build commands, Nix, SD card dev runs and the emulator</b></summary>

#### Environment setup

Either use the [devcontainer](https://containers.dev/) (vscode prompts you to
reopen the repo in it), or set up natively. CMake is required, and a script
does the rest:

```
~/hdzero-goggle$ ./setup.sh
```

Note: unpacking the repository on Windows can damage files and break builds.

#### Build

```
~/hdzero-goggle$ cd build_goggle2          # or build_goggle / build_boxpro
~/hdzero-goggle/build_goggle2$ make clean all -j $(nproc)
```

The firmware lands in `build_goggle2/out/HDZERO_GOGGLE2-v1.1-77-198-9.6.0-<commit>.bin`.

To bundle the ELRS Backpack like CI does, run `scripts/build_backpack.sh`
before building (needs Python; it installs PlatformIO).

#### Nix

With [nix](https://nixos.org/download/) and flakes enabled:

```shellSession
nix build .#goggle-app
nix build .#goggle2-app
nix build .#boxpro-app
```

`nix flake check` builds all three without leaving `result` links.

#### Running from the SD card (development)

The goggles run `develop.sh` from the SD card root if it exists, so you can test
a build without flashing:

```
/develop.sh
/HDZGOGGLE
```

```
#!/bin/sh
if [ -e /mnt/extsd/HDZGOGGLE ]; then
	/mnt/extsd/HDZGOGGLE &
else
	/mnt/app/app/HDZGOGGLE &
fi
```

#### Emulator

Needs build tools and SDL2 (`sudo apt-get install build-essential libsdl2-dev`).

```
~/hdzero-goggle$ mkdir build_emu && cd build_emu
~/hdzero-goggle/build_emu$ cmake .. -DEMULATOR_BUILD=ON -DCMAKE_BUILD_TYPE=Debug -DHDZ_GOGGLE=ON -DHDZ_BOXPRO=OFF -DHDZ_GOGGLE2=OFF
~/hdzero-goggle/build_emu$ make -j $(nproc)
~/hdzero-goggle/build_emu$ ./HDZGOGGLE
```

Keys: `a` right button, `w`/`s` wheel up/down, `d` wheel press, `F11` full screen.

</details>

---

## HDZero community

Official HDZero [Discord](https://discord.gg/kGsnEDMb2V) and
[Facebook group](https://www.facebook.com/groups/hdzero). Please don't take bugs
in this custom firmware to the official channels; open an issue here instead.
