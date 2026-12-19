<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Goggle theme editor

A web page for making colour themes and status bar logos for the custom goggle
firmware. Live at <https://hdzero-theme-editor.bolagnaise.workers.dev/>.

- Pick a starting theme, change any of the ten menu colours and watch them on a
  1920×1080 preview of the goggle menus (Scan Now, Theme and slider pages).
- Make a logo from an image (resize, move, make a solid background see-through)
  or from text, drawn at the goggle's 264×96 logo size.
- **Send to goggles** opens the goggle web app (`http://<goggle address>/#import`)
  in a new tab and hands it the theme with `postMessage`. The goggle page only
  accepts messages from this site's origin, and installs nothing until you
  press Install. The logo shows straight away; colours need a restart.
- Without Wi-Fi: download `theme.ini` and `logo.png`, copy them to the SD card
  root, and open Theme on the goggles. The theme is imported and Colors is set
  to Custom.

## OSD font

The **OSD font** panel turns a font image into the two sheets the goggles read
(16×32 glyphs of 24×36 and 36×54, 24-bit BMP, grey `#7F7F7F` see-through) and
previews it on the **FPV OSD** page with the chosen text colour.

- Takes HDZero `.bmp`/`.png` sheets (with or without the 6 px grid), and
  one-column `.png` fonts (Walksnail, WTFOS/DJI). Pick both files of a
  two-file font (`font_hd.png` + `font_hd_2.png`).
- **Send font to goggles** posts `{ type: "hdz-osd-font", font }` to the goggle
  app, where `font` is `{ format: "hdzero-osd-font", version: 1, color:
  "RRGGBB", name?, files?: { "BTFL_000.bmp": Blob, "BTFL_FHD_000.bmp": Blob } }`.
  Install uploads each sheet to `POST /api/osdfont/upload?name=&file=` and
  picks it with `POST /api/osdfont/select` (`font=`, `color=`).
- Click any of the 512 characters to replace it with your own image (a
  logo, a custom icon). It's fitted into the glyph at both sizes, and a solid
  background can be made see-through. Works on the built-in font too.
- Without Wi-Fi, download the two sheets into
  `resource/OSD/FONTS/<name>/` on the SD card and pick it under OSD › FC Font.

`osd-btfl-hd.png` and `osd-btfl-fhd.png` are the goggles' built-in Betaflight
sheets (upstream HDZero, MIT), used for the preview.

## Theme file

`theme.ini` (also accepted by `POST /api/theme` on the goggles):

```ini
[theme]
name=Glacier
bar_bg=#08111C
panel_bg=#0E1A28
primary=#4FB3FF
menu_border=#4FB3FF
select_bg=#1E5A8C
slider_active=#9AD8FF
title_text=#9AD8FF
go=#2F86D0
go_bright=#7CCBFF
go_dim=#1D5A8E
```

A `.hdztheme` download is JSON holding the same colours plus the logo:
`{ "format": "hdzero-theme", "version": 1, "name", "colors": {…}, "logo": "data:image/png;base64,…" }`.
The goggle web app's Theme tab uploads either file.

## Deploy

Static files in `public/`, served by a tiny Worker (`src/worker.js`) on the
free Workers plan:

```sh
cd tools/theme-editor
npx wrangler deploy
```

If the site moves to another address, update `EDITOR_URL` in
`mkapp/app/web/index.html` so the goggles accept themes sent from it.
