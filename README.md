# HDZero Goggles Custom Firmware

**Licence: GPL-3.0-or-later** for this firmware as a whole (the HDZero base code stays MIT). See [LICENSING.md](LICENSING.md).

Custom firmware for the HDZero Goggles, Goggles 2 and BoxPro, built from the open-source HDZero goggle project (MIT licence).

## Licence

This firmware is free. You can use, change and share it.

- The code inherited from the HDZero goggle project stays under the MIT licence. See [LICENSE](LICENSE); its copyright notices are kept as they were.
- The new work added in this firmware is licensed under the GNU General Public License v3.0 or later. See [LICENSE-GPL-3.0](LICENSE-GPL-3.0). New files carry an `SPDX-License-Identifier: GPL-3.0-or-later` header.
- The combined firmware, as built and distributed, is therefore under GPL-3.0. Anyone who distributes a build that includes this work must also publish its source code under the same terms.

## Environment Setup

The firmware can either be built in a [devcontainer](https://containers.dev/) or natively on a linux machine.

Note: decompressing the repository in Windows system may damage some files and prevent correct builds.

### Devcontainer Setup

This repository supports the [vscode devcontainer](https://code.visualstudio.com/docs/devcontainers/containers) integration.
To get started, install docker, vscode and the devcontainer extension.
A [prompt](https://code.visualstudio.com/docs/devcontainers/create-dev-container#_add-configuration-files-to-a-repository) to reopen this repository in a container should appear.

### Native Setup

CMake is required for generating the build files.
A bash script is supplied to take care of the bootstrap process:

```
~/hdzero-goggle$ ./setup.sh
```

## Building Firmware

In either of the above scenarios the firmware can be built via make.
An appropiate vscode build task ships with this repository as well.

Compiling HDZero Goggles:
```
~/hdzero-goggle$ cd build_goggle
~/hdzero-goggle/build_goggle$ make clean all -j $(nproc)
```

The firmware is generated as hdzero-goggle/build_goggle/out/HDZERO_GOGGLE-77-206-1.1.2-<commit>.bin
Tagged releases omit the commit suffix.

Compiling HDZero BoxPro:
```
~/hdzero-goggle$ cd build_boxpro
~/hdzero-goggle/build_boxpro$ make clean all -j $(nproc)
```

The firmware is generated as hdzero-goggle/build_boxpro/out/HDZERO_BOXPRO-77-211-1.1.2-<commit>.bin
Tagged releases omit the commit suffix.

### Building the firmware using nix

The nix build system can be used to build the firmware on any linux system.  
Make sure that nix [is installed](https://nixos.org/download/), and the [flakes feature](https://wiki.nixos.org/wiki/Flakes) is enabled.  
No bootstrapping or installation of any tools is required.

Use one of these commands to build the firmware

```shellSession
nix build .#goggle-app
nix build .#goggle2-app
nix build .#boxpro-app
```

To verify that all three targets build without creating `result` links, run `nix flake check`. It prints nothing on success.

After this succeeds, the firmware can be found under `./result` in the current directory.


## Loading the Firmware

Firmware can be either flashed via goggle menu or alternatively be executed via the SD Card with a custom development script.  An example of this development script is provided below.  The goggles automatically checks to see if the develop.sh script exists in the root of the SD Card and if found develop.sh is then executed.

The following files must be placed in the root of SD Card in this example. This script will then check to see if HDZGOGGLE binary has been found during bootup and if found then executed.

Otherwise, if the HDZGOOGLE binary is not detected, the goggles will continue to load the built-in executable which was previously flashed.

SD Card File Hierarchy:

```
/develop.sh
/HDZGOGGLE
```

Development script (develop.sh):

```
#!/bin/sh

# Load via SD Card if found
if [ -e /mnt/extsd/HDZGOGGLE ]; then
	/mnt/extsd/HDZGOGGLE &
else
	/mnt/app/app/HDZGOGGLE &
fi
```

## Phone Web App

With Wi-Fi on (Settings > Wi-Fi Module), open `http://<goggle address>/`
(the address shown on the Wi-Fi page, 192.168.2.122 by default in host mode)
in a phone browser to browse, play, download, star and delete DVR clips and
change the Record Options, without taking the SD card out. `.ts` clips play
in the browser through an HLS playlist of the original file (natively on
Safari and newer Chrome; other browsers use the bundled hls.js), so nothing
is converted on the goggles. Clips still being recorded are left alone,
transfers slow to 2 MB/s while recording so the recorder keeps the SD card,
and the server runs at low priority.

The first time, the phone asks for the 6-digit PIN shown on the Wi-Fi page
next to the address, then stays signed in. Five wrong PINs lock it for a
minute. To make a new PIN and sign every phone out, delete `pin` and
`token` under `[web]` in `setting.ini`. The default hotspot password is
public, so changing it is still a good idea. Turn the web app off with
`web_app=0` under `[wifi]` in `setting.ini`. In the emulator it listens on
port 8080.

## Wi-Fi

- The modes are called **Hotspot** (the goggles make their own network) and
  **Join Wi-Fi** (the goggles join yours).
- In Join Wi-Fi mode, clicking SSID opens a list of nearby networks with
  their signal, plus your saved networks. Pick a saved network to rejoin it
  without typing the password; pick a new one and only the password is
  asked for; open networks need nothing. "Hidden network..." lets you type a
  name. Up to 10 networks are saved (Func click on one, twice, forgets it),
  and the goggles join whichever saved network is in range.
- Hotspot uses WPA2-CCMP only (TKIP limited phones to 54 Mbit/s), 802.11n
  short guard interval, DTIM 1, and keeps phones connected at the edge of
  range. If the Wi-Fi driver refuses any of that, the old settings are used.
  Phones that joined before may need to forget the HDZero network once.
- The Wi-Fi chip (XR819) is 2.4 GHz only, single antenna, 20 MHz channels,
  so 5 GHz and 40/80 MHz channels are not possible on this hardware.

## Building the Emulator

Goggle source code can be built natively on the host machine and used for debugging.

### Library required

Requires build-essential tools and SDL2 development libraries (libsdl2-dev for debian) to be already installed.

```
sudo apt-get install build-essential libsdl2-dev
```

### Build and Run

Emulator support for both Goggle and BoxPro is supported by setting the appropriate compilation switches.

```
~/hdzero-goggle$ mkdir build_emu
~/hdzero-goggle$ cd build_emu
~/hdzero-goggle/build_emu$ cmake .. -DEMULATOR_BUILD=ON -DCMAKE_BUILD_TYPE=Debug -DHDZ_GOGGLE=ON -DHDZ_BOXPRO=OFF -DHDZ_GOGGLE2=OFF
~/hdzero-goggle/build_emu$ make -j $(nproc)
~/hdzero-goggle/build_emu$ ./HDZGOGGLE
```

### Emulator Keys

`a` = right button press
`w` = wheel up
`s` = wheel down
`d` = wheel center press
Use `F11` to toggle full screen where applicable.

## Support and Developer Channels

Join the official Discord server here:

https://discord.gg/kGsnEDMb2V

Or the official Facebook group:

https://www.facebook.com/groups/hdzero
