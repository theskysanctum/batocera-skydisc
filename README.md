# SkyDisc for Batocera

A `/userdata` overlay for Batocera (x86_64 PC). It adds:

- **Loader**: a drive scanner service that also mounts a burned CD/DVD by itself, a *SkyDisc* system in EmulationStation with its own platform logo, and a launch wrapper that reads a disc's `emu` and `rom` files (or a SkySet's `emu` and ROM file), copies missing BIOS files from the disc root `bios/` folder, and starts the game with `batocera-launch`.
- **Creator**: `skydisc-builder`, a command-line tool that makes loader discs, ISOs, CHD files and Xbox XISO images.

No Batocera image rebuild is needed, and nothing outside `/userdata` is changed.

## Requirements

- Batocera x86_64 PC with `/usr/bin/batocera-launch` (current Batocera releases; check with `ls -l /usr/bin/batocera-launch`). Older images that only have `emulatorlauncher.py` do not have this command.
- Python 3 (Batocera has it at `/usr/bin/python3`).
- Batocera's `/usr/bin/batocera-systems` (Batocera ships it). SkyDisc reads its BIOS list for the game's system. If the file is missing or has no entry for the system, SkyDisc writes a warning to the log and starts the game without copying BIOS files.
- `chdman` for the CHD jobs (Batocera ships it at `/usr/bin/chdman` or `/usr/bin/mame/chdman`). Sunset checks it and logs a warning if it is missing.
- An optical drive for burned CD/DVD loader discs, or for the `burn` job. The overlay includes a static `xorriso` burner, so no other burning tool is needed.
- Internet during install for `extract-xiso`, the Xbox ISO tool (x86_64 build from the XboxDev release, checked with SHA-256). Without internet the rest of SkyDisc still installs; choose **Update** for SkyDisc in Sunset later to get it.
- Sunset, the add-ons app for Batocera. SkyDisc is installed from Sunset's Ports menu; see *Install*.
- Root SSH access to install Sunset (`ssh root@batocera`).

This overlay was written against the Batocera source tree from December 2026. It has been installed and used on a real Batocera x86_64 machine: SkyDisc and its system logo work. The SkySet feature has not been tested on a real machine yet; see *What was checked* at the end.

## Install

SkyDisc has no installer script of its own. Install **Sunset**, the add-ons app for Batocera, and install SkyDisc from its list.

### One-line Sunset install

On Batocera (SSH, or F1 -> Applications -> xterm), run:

```
curl -fsSL https://theskysanctum.com/batocera-sunset/install.sh | sh
```

Then restart EmulationStation if the port does not show, open **Ports**, start **Sunset**, pick **SkyDisc** and choose **Install**. Sunset downloads the SkyDisc archive from this GitHub repository (`https://codeload.github.com/theskysanctum/batocera-skydisc/tar.gz/refs/heads/main`), unpacks it, copies the overlay into `/userdata`, enables and starts `skydisc_loader` (in `system.services`), downloads `extract-xiso` (with a SHA-256 check), checks for `chdman`, and installs the SkyDisc logo into the installed themes so the selected theme shows it. If EmulationStation is idle, Sunset asks it to reload its game lists. Otherwise restart EmulationStation or reboot so the system and logo load.

To update SkyDisc later, choose **Update** for SkyDisc in Sunset. To remove SkyDisc, choose **Remove** for SkyDisc in Sunset and confirm. Sunset stops and disables `skydisc_loader`, removes the SkyDisc files, old theme wrapper and unchanged SkyDisc logo copies, and keeps your own disc folders and builder output. You can also remove it from SSH with `python3 /userdata/roms/ports/.data/sunset/sunset_ui.py --remove-addon skydisc`.

To remove Sunset and its add-ons (including SkyDisc, Night Sky and RGSX):

```
curl -fsSL https://theskysanctum.com/batocera-sunset/install.sh | sh -s -- uninstall
```

This removes SkyDisc with the same cleanup as the Remove button. GitHub
repo add-ons run their optional uninstall.sh; files stay if a repo has no
script or if its script fails.

See the [Sunset README](https://github.com/theskysanctum/batocera-sunset#readme) for Sunset's own checks and options.

## What gets installed

```
/userdata/system/skydisc/
  platforms.json              platform key -> Batocera system map
  bin/skydisc-scan            drive scanner service program
  bin/skydisc-launch          EmulationStation launch wrapper
  bin/skydisc-builder         creator (command line)
  bin/xorriso                 static burner (GNU xorriso 1.5.8.pl02, GPLv3)
  bin/extract-xiso            Xbox ISO tool (downloaded by Sunset, x86_64)
  licenses/xorriso-NOTICE.txt source and license note for xorriso
  licenses/extract-xiso-LICENSE.TXT  extract-xiso license (downloaded with it)
  lib/skydisc_common.py       shared disc rules
  lib/skydisc_optical.py      mounts a burned CD/DVD under /media
  lib/skydisc_bios.py         reads batocera-systems and copies missing BIOS files
  lib/skydisc_iso.py          built-in ISO 9660 + Joliet writer
  theme/skydisc.svg           SkyDisc platform logo (pixel disc and wordmark, 660x136)
  theme/skydisc-w.svg         extra wheel-size copy of the logo
  theme/skydisc.png           PNG copy of the logo for themes that use PNG logos
  theme/skydisc-w.png         extra wheel-size PNG copy of the logo
  bios-state.json             temporary list of copied BIOS files (while a game runs)
/userdata/system/services/skydisc_loader
/userdata/system/configs/emulationstation/es_systems_skydisc.cfg
/userdata/system/skydisc-theme-copies.json  logo copies made by SkyDisc (removed on uninstall)
/userdata/roms/skydisc/       entry files (.skydisc); each SkySet uses one subfolder
```

SkyDisc is theme-agnostic: it does not write `/userdata/roms/skydisc/theme.xml`, so EmulationStation uses the selected theme for the SkyDisc system. Sunset copies the SkyDisc logos (`skydisc.svg`, `skydisc-w.svg`, `skydisc.png`, `skydisc-w.png`) into the logo folder of every installed theme in `/userdata/themes`, `/usr/share/emulationstation/themes` and `/userdata/system/configs/emulationstation/themes`. It finds each theme's logo folder by the system logo files in it (for example `art/logos` in Carbon and Night Sky, `tema/loghi/cleanui` and `tema/loghi/classic` in Clean UI), so Carbon, Clean UI, Night Sky and other themes keep their own layout and colors and show the SkyDisc logo. Existing logo files and custom `skydisc` logos are left alone. The current Night Sky theme includes its own copy of `skydisc.svg`, so SkyDisc leaves that file unchanged. SkyDisc only adds logo files: it does not write or change a theme's `theme.xml`, views or layout, and it does not change EmulationStation view settings, so the selected theme keeps its view type and layout. SkyDisc records each logo file it copies in `/userdata/system/skydisc-theme-copies.json`; uninstall removes only recorded copies that are still unchanged, so an existing or user-edited logo stays. Sunset also removes the old Carbon-based `theme.xml` and old theme wrapper made by older SkyDisc versions. If `/userdata/roms/skydisc/theme.xml` exists and was not made by SkyDisc, Sunset leaves it alone and writes a warning to the log; that custom file still overrides the selected theme for SkyDisc. A theme with no system-logo folder shows the SkyDisc name as text. Built-in themes under `/usr/share` live in Batocera's RAM overlay, so Sunset runs `batocera-save-overlay` after writing or removing those logo copies; if that fails, it logs a warning and the install or removal continues. Restart EmulationStation or reboot after install so the logo loads.

The log is `/var/log/skydisc-loader.log`.

## How the loader works

- `skydisc_loader` runs `skydisc-scan --daemon`. Every 5 seconds it makes a cheap check of mounted drives under `/media` (a drive added or removed, or a `root` marker appearing at a drive root). On a change, on service start and on service stop it does a full scan.
- Optical discs: Batocera mounts USB, SD and NVMe drives by itself, but not optical drives. On each check the scanner looks at `/dev/sr*`. When a drive holds a disc with an ISO 9660 or UDF filesystem, the scanner mounts it read-only at `/media/skydisc-sr0` (one folder per drive). The disc then scans like any other drive, so a burned loader CD/DVD shows its games without a manual mount. The scanner unmounts it when the disc is removed and on service stop.
- A full scan reads every mounted drive up to 4 folders deep (at most 2000 folders), and finds folders that hold the `root` marker. A folder with `root`, `emu` and `rom` is one game. A folder with `root` and `emu` and no `rom` marker is a **SkySet** (see below). One disc can hold several SkySet folders. A SkySet can sit directly at the drive or disc root, in a folder, or in a nested collection.
- `emu` holds one platform key. It is mapped to a Batocera system with `platforms.json` (276 keys: all 275 systems in Batocera's `es_systems.yml`, plus the alias `amigaocsecs` -> `amiga500`; other keys map to the same name, for example `psx` -> `psx` and `megadrive` -> `megadrive`). This includes Batocera's ports, applications, Windows and system folders. Keys that Batocera does not list as a system, such as `teknoparrot`, `switch` and `voxatron`, are skipped. A disc or SkySet with an unknown key, a missing ROM file or a `rom` path outside its folder is skipped; the reason is written to the log.
- A **SkySet** folder holds one platform's games directly in the folder. Several SkySet folders can sit on one disc, and they share one `bios/` folder at the disc root:

  ```
  My Disc/
    bios/              shared by every SkySet on this disc
      scph5501.bin
    PSX Favorites/
      root
      emu       one line: psx
      Alpha.chd
      Beta.chd
    SNES Favorites/
      root
      emu       one line: snes
      Delta.sfc
  ```

  A SkySet can also sit directly at the drive or disc root. Put `root`, `emu` and the ROM files there, with no extra folder:

  ```
  My Disc/
    root
    emu       one line: psx
    Alpha.chd
    Beta.chd
  ```

  Every ROM file in a SkySet is one game. Two files with the same name before the extension count as one game: a `.cue` wins over `.bin` track files; for other pairs the first file is kept and a warning goes to the log. A SkySet with no ROM files is skipped with a log line.
- Each valid disc becomes one entry file `/userdata/roms/skydisc/<Game Name>.skydisc`. Each SkySet game becomes `/userdata/roms/skydisc/<SkySet folder>/<Game Name>.skydisc`, so EmulationStation shows a folder named after the SkySet folder; open it and pick a game. A SkySet at the drive or disc root uses the name of that root folder (for an optical disc, `skydisc-sr0`). Two discs or SkySets with the same folder name get a qualifier with their collection or drive name. EmulationStation lists the entries under **SkyDisc**, which appears once at least one entry exists.
- When you start a game, the wrapper `skydisc-launch` reads the entry, then the disc's `emu` and `rom` files (or, in a SkySet, the folder's `emu` and the entry's ROM file), and runs:

  ```
  /usr/bin/batocera-launch <your ES arguments> -system <batocera system> -rom <disc or SkySet folder>/<rom file>
  ```

  EmulationStation's own arguments (`-p1index`, `-gameinfoxml`, `-systemname`, ...) are passed through. Emulators, cores and per-system settings therefore work as usual in Batocera (for example `psx.emulator=...` in `batocera.conf`). What can run depends on the emulator's support for the disc's ROM file (CHD, CUE/BIN, ISO, ...).
- **BIOS files**: A disc root (the root of the mounted disc or drive) can hold a `bios/` folder beside the game folders. One `bios/` folder at the disc root serves every SkySet on that disc. When you start a game, the wrapper gets the Batocera system name from `emu` (mapped by `platforms.json`) and reads that system's `biosFiles` paths from `/usr/bin/batocera-systems`. For each path (for example `bios/scph5501.bin` or `bios/ps2/ps2-0230a-20080220.bin`), it looks for the same relative path inside the disc root `bios/` folder and copies it into `/userdata/bios/` only when the target file does not exist. It creates missing subfolders. It never overwrites an existing BIOS file, and it ignores files that Batocera does not list for that system. It records the files it copied in `/userdata/system/skydisc/bios-state.json`, waits for `batocera-launch` to finish, then removes only those copied files (and empty folders it made). A `bios-state.json` left by a crash is cleaned at the next launch. If `batocera-systems` is missing or has no entry for the system, the wrapper writes a warning to the log and starts the game without copying BIOS files.
- On service stop, all `.skydisc` entries are removed. The service is enabled at boot through Batocera's normal service setting, so it is listed under **SERVICES** in EmulationStation.
- If you add a disc folder to a drive that is already plugged in, the drive list does not change, so run a manual refresh or restart the service:

  ```
  /userdata/system/skydisc/bin/skydisc-scan --once
  batocera-services restart skydisc_loader
  ```

  Other service commands: `batocera-services stop|start|status skydisc_loader`, and `batocera-services enable|disable skydisc_loader` to switch it on or off at boot.

## Creator: `skydisc-builder`

The source folder for loader jobs has one folder per platform key, with ROM files inside:

```
/userdata/skydisc-src/
  psx/Crash Bandicoot (USA).chd
  megadrive/Sonic The Hedgehog (USA, Europe).md
  bios/scph5501.bin
  bios/ps2/ps2-0230a-20080220.bin
```

Every job prints where it wrote the result. Use `-o DIR` to pick the output folder (default: next to the source), `--force` to replace an existing result, `--label NAME` to set the ISO label.

```
B=/userdata/system/skydisc/bin/skydisc-builder

# Loader disc as a folder (copied to a USB drive or burned with any tool)
$B loader-folder /userdata/skydisc-src

# Loader disc as an ISO (ISO 9660 + Joliet, written by the built-in writer)
$B loader-iso /userdata/skydisc-src

# Any folder as an ISO
$B iso /userdata/some-folder --label MYDISC

# Disc images to CHD with Batocera's chdman
$B chd game.cue                 # CUE or GDI -> createcd
$B chd game.iso                 # anything else -> createdvd
$B chd-to-iso game.chd          # DVD CHD -> ISO
$B chd-to-cue game.chd          # CD CHD -> CUE and BIN track(s)

# Xbox ISO (XISO) for xemu with extract-xiso
$B xiso /userdata/xbox-src/halo-2              # folder -> halo-2.iso
$B xiso /userdata/xbox-dumps/game-redump.iso   # full disc ISO -> XISO in place
$B xiso-extract /userdata/roms/xbox/game.iso   # XISO -> game/ folder

# Write an ISO to the optical drive (erases the disc; needs --yes)
$B burn /userdata/skydisc-out/skydisc-src.iso --device /dev/sr0 --yes
```

Loader jobs follow these rules:

- Source folders must be platform keys that Batocera can run. A top-level `bios/` folder is not a platform key: loader jobs copy it, with all its subfolders, to the disc root `bios/` folder. Hidden files and folders in `bios/` are skipped.
- One ROM per game, and game name and file name each at most 64 characters (the Joliet limit). Names inside `bios/` have the same 64-character limit per file or folder name.
- Each game is written as `<key>/<game>/root`, `emu`, `rom` and the ROM file; `root` contains `disc`, `emu` contains the key, `rom` contains the file name. The optional `bios/` folder sits beside the platform folders at the disc root.
- Loader jobs write to `<source folder name>-disc/` or `<source folder name>.iso` in the output folder. They still make one game per folder. A hand-made disc can use one or more SkySet folders instead; see *How the loader works*.

XISO jobs use `extract-xiso`:

- `xiso <folder>` makes `<folder>.iso` in the output folder (`-o` and `--force` work as usual).
- `xiso <image.iso>` rewrites a full Xbox disc dump in place. `extract-xiso` keeps the old image as `<image>.old`; do not give `-o` with an image.
- `xiso-extract <image.iso>` unpacks an Xbox ISO into a folder named after the image (`-o` and `--force` work as usual).

Limits of the creator on Batocera:

- The ISO writer handles files under 4 GiB, up to 7 folders below the root, no symlinks, and names up to 64 characters. It writes plain ISO 9660 names plus Joliet names; Linux (and therefore Batocera) mounts the Joliet tree, so long names, spaces and non-ASCII characters are kept.
- `burn` uses the bundled `bin/xorriso` first. It is a static x86_64 build of GNU xorriso 1.5.8.pl02 (GPLv3); the source link and build notes are in `licenses/xorriso-NOTICE.txt`. If that file is missing, `burn` looks for `growisofs`, `xorriso`, `wodim` or `cdrecord` on `PATH`.
- `xiso` and `xiso-extract` need `bin/extract-xiso` (BSD-4-Clause, x86_64 only). Sunset downloads it from the pinned XboxDev release `build-202609111233`, checks its SHA-256 and installs its license file. If the download fails, Sunset logs a warning and the rest of SkyDisc still installs.
- RVZ output is not included: Batocera's Dolphin is built without DolphinTool.

## What was checked

Built and checked on a Linux PC, and installed on a real Batocera x86_64 device:

- Real Batocera device: SkyDisc works. It was installed, the loader service started, EmulationStation showed the SkyDisc system and its logo, and SkyDisc launched games. Disc-root BIOS support worked: missing files were copied into `/userdata/bios` and removed after the game exited. (That install used an older Carbon-based system theme; Sunset now installs theme-agnostic logo copies.)
- Python files compile; the service script passes `bash -n`; the ES config file is well-formed XML.
- Scanner `--once`: valid discs at different depths, a disc at a drive root, duplicate names, an unsupported platform key and a missing ROM file. Entries, qualifiers and log lines were correct, and a removed disc's entry was removed. A SkySet with two ROM files made a folder with two entries; removing one ROM removed one entry; eject removed the folder. An empty SkySet and two files with the same game name were logged as problems, and a `.cue` with a `.bin` track file became one `.cue` game.
- Scanner `--daemon`: a new entry appeared after a marker change at a drive root; on SIGTERM the daemon removed its entries and logged the stop.
- Optical mount with stub `blkid`, `mount` and `umount` commands and a fake mount table (a temp folder stood in for `/media`): an `iso9660` disc and a `udf` disc were mounted read-only at `skydisc-sr0` and `skydisc-sr1` in that folder. A drive with no disc, a drive with a non-optical filesystem and a drive mounted by hand were left alone. A failed mount was logged once. An ejected disc, a removed drive and service stop unmounted the folder. A `--once` scan found the games on a mounted optical disc and wrote the entry, and a removed disc removed the entry. The daemon mounted a disc inserted while it was running, and removed the entry after an eject.
- Wrapper with a stub launcher: it passed the expected `-system psx -rom <disc>/<rom file>` arguments and the ES arguments through, and rejected a `rom` value pointing outside the disc folder. A SkySet game entry used the SkySet `emu` system and ROM path, and a tampered `rom` value outside the SkySet folder was rejected. Scanner entries record the drive mount root so the wrapper can find the disc root `bios/` folder.
- BIOS files with a stub `batocera-systems` and a stub launcher: missing BIOS files from the disc root `bios/` were copied into a test `/userdata/bios`, including a nested path; an existing BIOS file was left unchanged and never overwritten; files not listed for the system were ignored; after the stub game exited, only copied files and empty folders made by SkyDisc were removed, and the existing files stayed. The wrapper returned the stub game's exit code. A stale state file from a killed run was cleaned at the next launch. A missing `batocera-systems` logged a warning but the game still started. The helper read the expected paths from a fake systems table and from the `batocera-systems` script in the Batocera source tree (`psx` and `ps2` paths).
- Platform keys: `platforms.json` lists all 275 systems in Batocera's `es_systems.yml` plus the `amigaocsecs` -> `amiga500` alias. A disc with a newly added key (`ports`) resolved to `-system ports`; `teknoparrot` was rejected.
- Creator `loader-folder` and `loader-iso`: folder layout, marker contents and ROM bytes were checked; the ISO was read back with the independent `pycdlib` library (Joliet names, Unicode names, empty file, multi-sector file, loader layout) and all contents matched. A source `bios/` folder was copied to the disc root with its nested path, hidden files were skipped, a top-level `bios/` folder was not treated as a platform key, a `bios/`-only source still stopped with "No games found", and the loader ISO listing showed `/bios/scph5501.bin` and `/bios/ps2/nested.bin`.
- Creator `iso` on a folder with nested folders, spaces, Unicode and an empty file: all files read back correctly with `pycdlib`.
- Creator `chd`, `chd-to-iso`, `chd-to-cue` with a stub `chdman`: the correct modes (`createcd`, `createdvd`, `extractdvd`, `extractcd`) and arguments were passed.
- Bundled `xorriso`: the file is a static x86_64 ELF build (no interpreter) and reports GNU xorriso 1.5.8.pl02. It wrote an ISO from a test folder with `-as mkisofs`; the ISO had the `CD001` signature and `xorriso -find` listed the files, including a name with a space.
- Creator `xiso` and `xiso-extract` with a stub `extract-xiso`: folder create (`-c`), in-place rewrite (`-r`, old image kept as `.old`), extract (`-x -d`), output paths, `--force` refusal and replace, missing tool, missing source, tool failure and a run that made no output.
- Creator `burn`: used the bundled `bin/xorriso` path by default and passed `-as cdrecord -v -eject dev=<device> <iso>`; used an override when set; used a `wodim` on `PATH` when the bundled file was missing; no burner, no `--yes` and no drive each stopped with the expected message.
- SkyDisc install through Sunset (Linux PC, test userdata folders): Sunset installed the overlay from this repository's GitHub archive with the expected files, permissions and executable bits. It checked `extract-xiso` with SHA-256, warned but still installed when the XISO download failed, logged the missing-`chdman` warning, and installed theme logo copies in fake Carbon, Clean UI and Night Sky theme folders.
- Theme logo: `skydisc.svg` and `skydisc-w.svg` are well-formed XML with a 660x136 viewBox and only filled `<path>` elements (no text, fonts or external files); `skydisc.png` and `skydisc-w.png` are 660x136 PNG copies. SkyDisc no longer writes a system `theme.xml`. Sunset copies only the logo files into the logo folders it finds in installed themes: `art/logos` for Carbon and Night Sky, `tema/loghi/cleanui` (SVG) and `tema/loghi/classic` (PNG) for Clean UI. It does not change a theme's `theme.xml`, view files, layout, or EmulationStation view settings. Fake Carbon, Clean UI and Night Sky theme folders in Sunset's tests cover SVG and PNG logo folders, skipped regional and non-logo folders, old theme override and wrapper removal, existing and edited or custom logos kept (including a pre-existing `skydisc.svg` in a theme), unchanged theme `theme.xml` and view files, unchanged view settings, the overlay save command and its failure warning. On WSL, a check with the current Night Sky theme folder and fake Carbon and Clean UI layouts put the expected SVG and PNG logos in place, kept pre-existing logos, and removed only the copies recorded by SkyDisc. Sunset's Remove action removes old SkyDisc theme files, the old wrapper and recorded unchanged logo copies in built-in and user themes, and saves the overlay when built-in theme files changed; tests cover this.

Not checked yet on a real Batocera device: the SkySet feature, service start/stop at boot through `batocera-services` and `S99userservices`, real optical discs, real `chdman` conversions, real burning to a disc, real Xbox image conversions with `extract-xiso` (the xiso job tests used a stub; the real downloaded binary was only started with `-h`); theme logo copies in real Carbon, Clean UI and Night Sky themes; and `batocera-save-overlay` on a real Batocera boot partition.
