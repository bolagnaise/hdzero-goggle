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
