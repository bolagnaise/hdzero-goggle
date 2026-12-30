# Setup guides

How to set up each feature of the firmware, for release 2.0. The steps are written for Goggles 2. A few menus differ on the original Goggles and the BoxPro.

**Wi-Fi:** Goggles 2 and the BoxPro+ have it built in. The original Goggles need the Expansion Module V2. The standard BoxPro doesn't have it.

Hold the dial to open the menu, turn it to move, and click it to choose. **Func** is the button on the right.

- [Install and update](#install-and-update)
- [Dial and buttons](#dial-and-buttons)
- [Channels and video sources](#channels-and-video-sources)
- [Recording your flights](#recording-your-flights)
- [OSD and telemetry files](#osd-and-telemetry-files)
- [Playback and SD card](#playback-and-sd-card)
- [Set up Wi-Fi](#set-up-wi-fi)
- [Phone app and live view](#phone-app-and-live-view)
- [Set up the OSD](#set-up-the-osd)
- [OSD fonts and layout](#osd-fonts-and-layout)
- [Themes and logos](#themes-and-logos)
- [ELRS Backpack](#elrs-backpack)
- [Set the clock](#set-the-clock)
- [Picture and HDMI In](#picture-and-hdmi-in)
- [Set up audio](#set-up-audio)
- [Power, fans and sleep](#power-fans-and-sleep)
- [Race Mode](#race-mode)
- [Record only your flights](#record-only-your-flights)
- [Cut a clip](#cut-a-clip)
- [Steadier analog picture](#steadier-analog-picture)

## Install and update

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#install-and-update)**

You'll need: a FAT32 SD card; a charged battery.

1. **Download the right file.** On a computer, open the [latest release](https://github.com/bolagnaise/hdzero-goggle/releases/latest), and download the file for your goggles: `HDZERO_GOGGLE2` for Goggles 2, `HDZERO_GOGGLE` for the original Goggles, or `HDZERO_BOXPRO` for the BoxPro.
2. **Copy it to the SD card.** Copy the file to the top level of a FAT32 SD card, not inside a folder. Keep only one firmware file on the card.
3. **Open Firmware.** Put the card in the goggles. Hold the dial to open the menu, scroll down to Firmware, and click.
4. **Choose Update Goggle.** Scroll to Update Goggle, and click.
5. **Check the file.** The goggles find the file on your card and show its name. Scroll down to Update Goggle in this box, and click.
6. **Confirm and wait.** Click once more to start. Flashing takes a few minutes. Do not turn the goggles off until they say the update is complete.
7. **Restart.** Now unplug the goggles and plug them back in. Your settings are kept.
8. **Check the version.** To check it worked, open Firmware again. The version is on the top line.
9. **Optional: the backpack.** For telemetry files, Arm recording, and changing your drone's channel, also click Update ESP32. See [ELRS Backpack](#elrs-backpack).

## Dial and buttons

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#dial-and-buttons)**

1. **Open the menu.** While you're watching video, hold the dial for a second to open the menu.
2. **Move and select.** Turn the dial to move. Click it to go into a page, or to change a setting.
3. **Go back.** Hold the dial to go back.
4. **Shortcuts in video.** While you're watching video, turn the dial to choose a channel, and click to switch to it. Click the dial to show or hide the OSD. Press the Func button on the right to start or stop recording. Hold Func to change the fan speed.
5. **Open Input.** To change those shortcuts, open the menu, and scroll down to Input, near the bottom.
6. **Choose an action.** Pick a control, like Right double, which means pressing Func twice. Click to open its list, scroll to the action you want, and click again.
7. **Good to know.** These shortcuts only work while you're watching video. In the menu, the dial and Func keep their normal jobs.

## Channels and video sources

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#channels-and-sources)**

1. **Scan for your drone.** Power up your drone. Open the menu, and click Scan Now. On Goggles 2 and BoxPro, turn the dial to choose HDZero, Analog, or Auto, which looks for both.
2. **Pick a channel.** Click to start the scan. When it's done, scroll to your channel in the results, and click to watch it.
3. **Choose a source.** To pick a source yourself, open the Source page. Click HDZero, Analog, HDMI In, or AV In, and the picture opens straight away.
4. **Match your settings.** HDZero bandwidth, further down, has to match your video transmitter. If you fly with narrow, set it to Narrow. Not sure? Choose Auto.
5. **Choose what happens at start-up.** Now open Startup Scan. On scans every time. Last goes back to the last channel you used. Off opens the menu without scanning.
6. **Boot to Source.** Last is the default. If you always fly the same system, you can also set the source here, and turn on Boot to Source.
7. **Analog Filter.** If you fly analog on Goggles 2 or BoxPro, the Source page also has an Analog Filter. It keeps the picture steady when the signal drops. See [Steadier analog picture](#steadier-analog-picture).

## Recording your flights

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#recording)**

> [!NOTE]
> Screen, Arm and Connected: not yet tested on real goggles.

You'll need: an SD card in the goggles.

1. **Open Record Option.** Put an SD card in, open the menu, scroll down to Record Option, and click.
2. **Choose a Record Mode.** Record Mode has five choices. Auto starts when video appears, and stops when it goes. It's the default, and it suits most people.
3. **Manual.** Manual only records when you press the Func button.
4. **Screen.** Screen records whatever the goggles show, menus included. Start it with Func while you're watching video.
5. **Arm.** Arm starts when your drone arms, and stops when it disarms. It needs the backpack and telemetry set up first. Without them, it works like Auto.
6. **Connected.** Connected is like Auto, but it only starts while your radio is linked to your own drone. See [Record only your flights](#record-only-your-flights).
7. **Pick a format and quality.** Record Format can be TS or MP4. TS is the default. Record Bitrate sets the quality. Higher looks better, but takes more space.
8. **Keep space on the card.** Turn on Rolling Recording, and the oldest clips are deleted when the card gets full. Clips you've starred are kept.
9. **Stop clips splitting.** Auto DVR Stop Delay keeps recording through short dropouts, so one flight stays one clip. Click it, turn the dial to choose the seconds, and click again.
10. **Fly.** Hold the dial to leave, and go flying. Your clips are saved in `DCIM/100HDZRO` on the card.

## OSD and telemetry files

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#osd-and-telemetry-files)**

> [!NOTE]
> Telemetry files: not yet tested on real goggles.

You'll need: an SD card; for telemetry: an ELRS radio with a backpack.

1. **Open Record Option.** Open the menu, and go to Record Option.
2. **Set Record OSD.** Scroll to Record OSD. Video burns the OSD into the recording. File keeps the video clean, and saves the OSD separately. Both does both, and Off saves neither.
3. **Find the OSD file.** Each clip gets a file with the same name, ending in `.osd`. Open the clip and that file together in [Walksnail OSD Tool](https://github.com/avsaase/walksnail-osd-tool) to draw a sharp OSD over your video.
4. **Flash the backpack.** The telemetry file needs radio data, so first go to Firmware, and click Update ESP32. You only do this once.
5. **Bind and turn on telemetry.** Turn on the Backpack on the ELRS page, and bind it to your radio. Then on your radio, open the ELRS script, choose Backpack, and set Telemetry to ESPNOW. On older ELRS versions, set it to On.
6. **Fly.** Now each clip also gets an `.srt` subtitle file, with link quality, battery, GPS position, and speed. Most video players show it if it sits next to the clip.

## Playback and SD card

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#playback-and-sd-card)**

You'll need: an SD card with some clips.

1. **Open Playback.** Open the menu, scroll to Playback, and click. The newest clips come first.
2. **Watch a clip.** Scroll to a clip and click to play it. While it plays, turn the dial to skip. A faster turn skips further. Hold the dial to close it.
3. **Keep just the good part.** You can also cut a part out of a clip, right on the goggles. See [Cut a clip](#cut-a-clip).
4. **Star the good ones.** Press Func to star a clip. Starred clips are kept when you delete in bulk, and when Rolling Recording needs space.
5. **Delete one clip.** To delete a clip, scroll to it, hold Func, and click the dial to confirm.
6. **Delete several clips.** To delete a group, press Func at that prompt instead. That marks the first clip. Then scroll to the last clip, hold Func, and click the dial to confirm.
7. **Open Storage.** For the card itself, go back to the menu and open Storage.
8. **Repair or format.** Repair SD Card fixes card errors. Format SD Card wipes everything, so copy your clips off first. Both ask you to click again to confirm. Scroll to cancel.
9. **Eject before you pull it.** Before you take the card out, choose Eject SD Card, and wait until the goggles say it's safe.

## Set up Wi-Fi

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#wifi)**

> [!NOTE]
> Network picker: not yet tested on real goggles.

You'll need: on the original Goggles, the Expansion Module V2 (for Wi-Fi).

1. **Open WiFi Module.** Open the menu, scroll to WiFi Module, and click.
2. **Turn it on.** Scroll to Enable, and click to set it to On.
3. **Option one: Hotspot.** In Hotspot mode, the goggles make their own network. It's best at the field. The name is HDZero, and the password is divimath, all lower case. You can change both here.
4. **Option two: Join Wi-Fi.** At home, change Mode to Join Wi-Fi, so the goggles use your own network. Then click the network name.
5. **Pick your network.** Choose your network from the list, and click. The goggles only use 2.4 gigahertz, so a 5 gigahertz network won't show up.
6. **Type the password.** A keyboard opens for the password straight away. Turn the dial to each letter, and click to type it. When you're done, press Func. The goggles remember up to ten networks.
7. **Apply.** Scroll to Apply Settings, click, and click once more to confirm.
8. **Find the address and PIN.** This page now shows the address to open on your phone, and a six digit PIN. You'll need both for the phone app.

## Phone app and live view

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#phone-app)**

> [!NOTE]
> Not yet tested on real goggles.

You'll need: a phone; an SD card with some clips; on the original Goggles, the Expansion Module V2 (for Wi-Fi).

1. **Turn on Wi-Fi.** On the goggles, open WiFi Module and turn it on. If you haven't done that yet, see [Set up Wi-Fi](#set-up-wi-fi).
2. **Connect your phone.** Put your phone on the same network. In Hotspot mode, that's the network called HDZero.
3. **Open the address.** In your phone's browser, go to `http://hdzero.local/`. If that doesn't open, type the number address shown on the goggles' Wi-Fi page.
4. **Enter the PIN.** Type the six digit PIN from the same page, and tap Unlock. Your phone stays signed in.
5. **Watch and save clips.** Tap a clip to play it. From here you can download the original, star it, or delete it.
6. **Watch live.** The Live tab shows what the goggles are showing, on up to two phones. On an iPhone, you need iOS 17.1 or later.
7. **Change recording settings.** The Settings tab has your recording options, so you don't need the dial.
8. **Change the look.** The Theme tab changes your theme, logo, and OSD.

## Set up the OSD

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#osd)**

1. **Open OSD.** Open the menu, scroll to OSD, and click.
2. **Show or hide it.** Show OSD turns it on or off. At Startup decides what you see when the goggles turn on.
3. **Match your camera shape.** Set Layout to match your camera's picture, 4x3 or 16x9.
4. **Stop screen burn-in.** Orbit moves the OSD slightly, so it doesn't burn into the screens. Leave it on Max unless the movement bothers you.
5. **Move the goggle's own icons.** To move the battery, clock, and other goggle icons, click Adjust OSD Elements.
6. **Choose an element.** Click Element, pick one from the list, and click again.
7. **Place it.** Show turns that icon on or off. Position X moves it sideways, and position Y moves it up and down. Click one, turn the dial, and click again.
8. **Save.** When you're happy, scroll to Save changes, and click. Click again to confirm.
9. **What about flight controller text?** This only moves the goggle's icons. Your voltage and flight timer come from your flight controller. To move those, see [OSD fonts and layout](#osd-fonts-and-layout).

## OSD fonts and layout

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#osd-fonts-and-layout)**

> [!NOTE]
> Phone app: not yet tested on real goggles.

You'll need: an SD card; for moving things: Wi-Fi on and your phone; on the original Goggles, the Expansion Module V2 (for Wi-Fi).

1. **Get a font.** Open the [theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/) in your browser, and find the OSD font panel. Drop in an HDZero font, or one made for Walksnail or WTFOS.
2. **Copy it to the card.** Download it, and copy the `resource` folder to the top level of your SD card. Each font has its own folder in `resource/OSD/FONTS/`.
3. **Choose the font.** On the goggles, open the OSD page, and scroll to FC Font. Click to step through the fonts on your card.
4. **Choose a colour.** Font Color is just below. Click to step through nine colours. It tints the white text, and it changes straight away.
5. **Move parts of the OSD.** To move things around, open the phone app, and go to the Theme tab. OSD Layout shows what your flight controller is sending right now.
6. **Move, hide, and save.** The arrows move the whole OSD. Or drag a box around one part, then drag it somewhere else, or hide it. Tap Save to goggles when you're done.

## Themes and logos

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#themes-and-logos)**

> [!NOTE]
> Sending over Wi-Fi: not yet tested on real goggles.

You'll need: a computer or phone; an SD card; on the original Goggles, the Expansion Module V2 (for Wi-Fi).

1. **Open Theme.** Open the menu, scroll to Theme, and click.
2. **Pick a logo.** Logo can be HDZero, FPV Rebels, or a picture from your SD card. It changes straight away.
3. **Use your own logo.** For your own, save it as logo.png at the top level of the card. Keep it under 512 kilobytes.
4. **Design a theme.** To make your own colours, open the [theme editor](https://hdzero-theme-editor.bolagnaise.workers.dev/) in a browser. Start from a preset, and change the colours you like. The preview shows how the menus will look.
5. **Put it on the card.** Download theme.ini, and the logo if you made one. Copy them to the top level of the card, then open the Theme page once, so the goggles load it. They choose Custom colours for you.
6. **Or send it over Wi-Fi.** You can also press Send to goggles in the editor while you're on the goggles' Wi-Fi, enter the PIN, and tap Install.
7. **Restart.** Restart the goggles, because colours only change after a restart.

## ELRS Backpack

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#elrs-backpack)**

> [!NOTE]
> Telemetry: not yet tested on real goggles.

You'll need: an ELRS radio with a backpack.

1. **Update the backpack.** Open the menu, go to Firmware, and click Update ESP32. The right version is built in, so you don't need any files. The text next to it says when it's ready to install. If a later release has a new one, do this again.
2. **Turn it on.** Next, open the ELRS page. The backpack is off by default. Click Backpack to turn it on.
3. **Start binding.** Scroll to Bind. When you click it, the goggles wait up to two minutes for your radio.
4. **Bind from your radio.** On your radio, open the ELRS script, and choose Bind. The goggles tell you when it worked.
5. **Send a channel.** Now you can change your drone's channel from the goggles. In video, turn the dial to a channel, then hold the dial. The goggles tune in, and tell your drone to change too.
6. **Send it automatically.** Or turn on Auto Send VTX, and it's sent every time you change channel. Do this while your drone is disarmed.
7. **Turn on telemetry.** For telemetry files and Arm recording, open the ELRS script on your radio, choose Backpack, and set Telemetry to ESPNOW.

## Set the clock

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#clock)**

You'll need: on the original Goggles, the Expansion Module V2 (for Wi-Fi).

1. **The easy way: Wi-Fi.** Open WiFi Module, turn it on, and use Join Wi-Fi, so the goggles can reach the internet. Then apply the settings. The time and time zone are then set for you.
2. **Hotspot won't do it.** The goggles' own hotspot has no internet, so it can't set the clock.
3. **By hand: open Clock.** To set it yourself, open the Clock page, near the bottom of the menu.
4. **Set the date and time.** Click a box, turn the dial to the right number, and click again. Do that for the date, and the time.
5. **Pick a format.** Then choose AM/PM, or 24 Hour.
6. **Save it.** Scroll to Set Clock, and click. Click once more to confirm.

## Picture and HDMI In

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#picture-and-hdmi)**

> [!NOTE]
> HDMI picture settings: not yet tested on real goggles.

1. **Open Image Setting.** Open the menu, scroll to Image Setting, and click. It opens over your live video, so you can see each change.
2. **Adjust the picture.** Click a setting, turn the dial, and click again. Panel is the brightness of the screens. Then there's picture brightness, saturation, and contrast.
3. **Each source has its own.** HDZero, Analog, and HDMI each keep their own picture settings. Changing one doesn't change the others. Pick the source on the top line.
4. **Save the screens.** Panel Auto Off turns the screens off when you're not using them. The default is 3 minutes.
5. **Focus the goggles.** If the picture looks soft, open Focus Chart and click. Adjust the focus until the lines look sharp, then click to leave.
6. **Use HDMI In.** To watch something over HDMI, plug it in, open Source, and click HDMI In.
7. **Goggle OSD over HDMI.** You can also choose which goggle icons show over HDMI. Open the OSD page, and set On HDMI In to All, Basic, or Off.

## Set up audio

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#audio)**

1. **Open Audio.** Open the menu, scroll to Audio, and click.
2. **Record sound.** Record Audio adds sound to your clips. Audio Source chooses where it comes from. Mic is the goggles' own microphone. Line In and AV In use a cable.
3. **Turn sound on or off.** Audio Output is the main switch for the headphone socket. Turn it off, and everything goes quiet.
4. **Set the volume.** DVR Playback is the volume of your clips. Live Volume is the sound while you fly. Click, turn the dial, and click again.
5. **Set the recording level.** Mic Gain and Line/AV Gain set how loud the recording is. If it sounds distorted, turn it down.
6. **Test it.** Use Run Test to check. Mic records for a few seconds, then plays it back to you.

## Power, fans and sleep

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#power-fans-and-sleep)**

1. **Open Power.** Open the menu, scroll to Power, and click.
2. **Set the warning voltage.** Cell Mode works out your battery size for you. Warning Cell Voltage is when the goggles warn you. It's 3.5 volts per cell. For lithium ion packs, you may want it lower.
3. **Check the reading.** If the voltage looks wrong, measure your battery with a meter, and correct it with Voltage Calibration.
4. **Choose the warning.** Warning Type can be a beep, a message on screen, or both. Gradual starts earlier, and gets stronger as the battery drops.
5. **Set the fans.** Now open Fans. Leave Auto Control on, and the top fan speeds up as the goggles get hot. Your Top Fan setting is the slowest it will go.
6. **Go to sleep.** When you take a break, choose Go Sleep at the bottom of the menu, and click. The screens turn off, and the fans slow right down. Press any button to wake up.

## Race Mode

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#race-mode)**

> [!NOTE]
> Tested on Goggles 2 only. Arm recording with it: not yet tested.

1. **Open Race Mode.** Open the menu, scroll down to Race Mode, just below Startup Scan, and click.
2. **Turn it on.** Click Race Mode to set it to On. The three settings below it now choose what still starts.
3. **Recording.** Recording starts On. The picture comes up first, before the goggles even open the SD card. The recorder follows a moment later. If you turn it off, there's no DVR and no live view until you turn it back on and restart.
4. **WiFi and Clock.** This one is Off, so Wi-Fi, the phone app, and the clock sync don't start. If you need them later, open WiFi Module, and click Apply Settings.
5. **Backpack.** Backpack is Off too. It starts when you open the ELRS page. If Record Mode is set to Arm or Connected, it starts anyway, because they need it.
6. **Go straight to your channel.** On the Startup Scan page, leave Startup Scan on Last, and the goggles open the last channel you used.
7. **Restart.** Now turn the goggles off and on. The first start sets things up, so the second one is the fast one. The screens stay dark until the picture comes up. That's normal. In our tests on Goggles 2, the picture came up after 9 to 10 seconds, instead of about 20.
8. **Go back to normal.** To start everything again, open Race Mode, set it to Off, and restart. Your three choices are kept.

## Record only your flights

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#only-your-flights)**

> [!NOTE]
> Connected: not yet tested on real goggles.

You'll need: an SD card; for Only My Name: your name on your Betaflight OSD; for Connected: the ELRS backpack and telemetry.

1. **Put your name on the OSD.** The first way looks for your name in the video. In Betaflight, open the OSD tab, and turn on Pilot Name or Craft Name.
2. **Open Record Option.** On the goggles, open the menu, scroll to Record Option, and click.
3. **Turn on Only My Name.** Scroll to Only My Name, and click. A keyboard opens.
4. **Type your name.** Turn the dial to each letter, and click to type it. Use the same name as on your OSD. Capitals don't matter. When you're done, press Func.
5. **What it does.** Now automatic recording waits until your name is on the screen. Change channel, and it waits for your name again. You can still press Func to record anyone, any time.
6. **Or use your phone.** You can type your name in the phone app too, under Settings. For more than one name, put a comma between them.
7. **The second way: Connected.** Connected doesn't use your name. Set Record Mode to Connected, and it works like Auto, but only starts while your radio is linked to your own drone.
8. **Set up telemetry.** Connected needs the backpack and telemetry, the same as Arm. See [ELRS Backpack](#elrs-backpack). If ELRS is on but there's no telemetry, nothing records by itself. If ELRS is off on the goggles, it works like Auto.
9. **Good to know.** With both on, the goggles need to see your name, and be connected to your drone. Only My Name works on HDZero. Analog and HDMI In record as usual.

## Cut a clip

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#cut-a-clip)**

> [!NOTE]
> Not yet tested on real goggles.

You'll need: an SD card with some clips.

1. **Open Playback.** Open the menu, scroll to Playback, and click.
2. **Play the clip.** Scroll to the clip, and click to play it.
3. **Go to the start.** Turn the dial to skip to where your cut should start.
4. **Mark the start.** Hold the Func button. A message shows the time your cut starts at.
5. **Go to the end.** Now turn the dial to where the cut should end. Went too far? Turn it back.
6. **Save it.** Hold Func again. The clip pauses while the cut is saved. Hold the dial if you want to cancel.
7. **Find your cut.** Hold the dial to leave the clip. The new one is in the list, with `_cut` at the end of its name. You can make more than one from the same clip.
8. **Good to know.** The cut keeps the original quality. It can start up to about a second early, so check the start. The `.osd` and `.srt` files aren't copied to the new clip.

## Steadier analog picture

**[▶ Watch the video](https://bolagnaise.github.io/hdzero-goggle/#analog-filter)**

> [!NOTE]
> Not yet tested on real goggles.

You'll need: Goggles 2 or BoxPro; an analog drone.

1. **Open Source.** Open the menu, scroll to Source, and click.
2. **Go to Analog Filter.** Scroll down to Analog Filter, below Analog Ratio. Each click changes to the next choice.
3. **Normal.** Normal is the default. It holds the picture through short dropouts, and doesn't change how it looks.
4. **Soft.** Soft holds it too, smooths the picture, and takes out some of the noise.
5. **Sharp.** Sharp makes edges crisper.
6. **Range.** Range is for weak signals. It takes out the most noise, and hangs on to the picture the longest.
7. **Off.** Off is how the goggles worked before this release.
8. **Pick one and fly.** Click until you see the one you want. It's saved straight away. Start with Normal, and try Range if you fly far.

## Advanced: setting.ini

A few options aren't in the menus. They go in
`/mnt/app/setting.ini` on the goggles, which you can edit over SSH. Turn SSH on
under **WiFi Module → System**. Restart the goggles afterwards.

| Section | Setting | What it does |
|:--|:--|:--|
| `[wifi]` | `web_app=0` | Turns the phone app off. |
| `[clock]` | `wifi_sync=0` | Stops the clock setting itself over Wi-Fi. |
| `[web]` | delete `pin` and `token` | Makes a new PIN and signs every phone out. |
