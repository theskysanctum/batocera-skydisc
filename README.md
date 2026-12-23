# SkyDisc for Batocera

A `/userdata` overlay for Batocera (x86_64 PC). It adds three things with one installer:

- **Installer**: `install.sh` copies the overlay into `/userdata`, enables and starts the service.
- **Loader**: a drive scanner service that also mounts a burned CD/DVD by itself, a *SkyDisc* system in EmulationStation, and a launch wrapper that reads the disc's `emu` and `rom` files and starts the game with `batocera-launch`.
- **Creator**: `skydisc-builder`, a command-line tool that makes loader discs, ISOs and CHD files.

No Batocera image rebuild is needed, and nothing outside `/userdata` is changed.

## Requirements

- Batocera x86_64 PC with `/usr/bin/batocera-launch` (current Batocera releases; check with `ls -l /usr/bin/batocera-launch`). Older images that only have `emulatorlauncher.py` do not have this command.
- Python 3 (Batocera has it at `/usr/bin/python3`).
- `chdman` for the CHD jobs (Batocera ships it at `/usr/bin/chdman` or `/usr/bin/mame/chdman`).
- An optical drive for burned CD/DVD loader discs, or for the `burn` job.
- A burning tool only for the `burn` job (stock Batocera ships no burning tool).
- Root SSH access (`ssh root@batocera`).

This overlay was written against the Batocera source tree from December 2026. It has **not been run on a real Batocera machine yet**; see *What was checked* at the end.

## Install

### One command (BUA and RGSX style)

On Batocera (SSH, or F1 -> Applications -> xterm), run:

```
curl -fsSL https://theskysanctum.com/batocera-skydisc/install.sh | sh

# remove it again
curl -fsSL https://theskysanctum.com/batocera-skydisc/install.sh | sh -s -- uninstall
```

This serves the `install.sh` of the `theskysanctum/batocera-skydisc` repository through GitHub Pages. The same file is also at `https://raw.githubusercontent.com/theskysanctum/batocera-skydisc/main/install.sh`. When the script is piped, it downloads the overlay archive (`https://codeload.github.com/theskysanctum/batocera-skydisc/tar.gz/refs/heads/main`), unpacks it into a temporary folder and installs from there. To use another source, set `SKYDISC_REPO_OWNER`, `SKYDISC_REPO_NAME`, `SKYDISC_REPO_BRANCH`, `SKYDISC_REPO_SUBDIR` (folder inside the repository; empty for the root) or `SKYDISC_ARCHIVE_URL` (a tar.gz URL). The script works with `sh` and `bash`.

### From a copy on the device

1. Copy this folder to Batocera, for example:

   ```
   scp -r batocera-skydisc root@batocera:/userdata/
   ```

2. Log in and run the installer:

   ```
   ssh root@batocera
   sh /userdata/batocera-skydisc/install.sh
   ```

3. The installer copies the files, enables `skydisc_loader` (in `system.services`) and starts it. If EmulationStation is idle it is asked to reload its game lists; otherwise restart EmulationStation or reboot.

Run `install.sh` again to update. To remove everything:

```
sh /userdata/batocera-skydisc/install.sh uninstall
```

`uninstall` removes the overlay files and the `.skydisc` entries; it does not touch builder output in your own folders. `--userdata DIR` lets you install into a different or test folder (the service is not registered then).

## What gets installed

```
/userdata/system/skydisc/
  platforms.json              platform key -> Batocera system map
  bin/skydisc-scan            drive scanner service program
  bin/skydisc-launch          EmulationStation launch wrapper
  bin/skydisc-builder         creator (command line)
  lib/skydisc_common.py       shared disc rules
  lib/skydisc_optical.py      mounts a burned CD/DVD under /media
  lib/skydisc_iso.py          built-in ISO 9660 + Joliet writer
/userdata/system/services/skydisc_loader
/userdata/system/configs/emulationstation/es_systems_skydisc.cfg
/userdata/roms/skydisc/       entry files (.skydisc)
```

The log is `/var/log/skydisc-loader.log`.

## How the loader works

- `skydisc_loader` runs `skydisc-scan --daemon`. Every 5 seconds it makes a cheap check of mounted drives under `/media` (a drive added or removed, or a `root` marker appearing at a drive root). On a change, on service start and on service stop it does a full scan.
- Optical discs: Batocera mounts USB, SD and NVMe drives by itself, but not optical drives. On each check the scanner looks at `/dev/sr*`. When a drive holds a disc with an ISO 9660 or UDF filesystem, the scanner mounts it read-only at `/media/skydisc-sr0` (one folder per drive). The disc then scans like any other drive, so a burned loader CD/DVD shows its games without a manual mount. The scanner unmounts it when the disc is removed and on service stop. `uninstall` also releases a leftover mount.
- A full scan reads every mounted drive up to 4 folders deep (at most 2000 folders), and finds folders that hold the three marker files `root`, `emu` and `rom`. A disc can sit at the root of the drive, in a folder, or in a nested collection.
- `emu` holds one platform key. It is mapped to a Batocera system with `platforms.json` (192 keys; for example `psx` -> `psx`, `megadrive` -> `megadrive`, `amigaocsecs` -> `amiga500`). The keys `teknoparrot`, `switch` and `voxatron` have no Batocera system and are skipped. A disc with an unknown key, a missing ROM file or a `rom` path outside its folder is skipped; the reason is written to the log.
- Each valid disc becomes one entry file `/userdata/roms/skydisc/<Game Name>.skydisc`. Two discs with the same folder name get a qualifier with their collection or drive name. EmulationStation lists the entries under **SkyDisc**, which appears once at least one entry exists.
- When you start a game, the wrapper `skydisc-launch` reads the entry, then the disc's `emu` and `rom` files, and runs:

  ```
  /usr/bin/batocera-launch <your ES arguments> -system <batocera system> -rom <disc folder>/<rom file>
  ```

  EmulationStation's own arguments (`-p1index`, `-gameinfoxml`, `-systemname`, ...) are passed through. Emulators, cores and per-system settings therefore work as usual in Batocera (for example `psx.emulator=...` in `batocera.conf`). What can run depends on the emulator's support for the disc's ROM file (CHD, CUE/BIN, ISO, ...).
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

# Write an ISO to the optical drive (erases the disc; needs --yes)
$B burn /userdata/skydisc-out/skydisc-src.iso --device /dev/sr0 --yes
```

Loader jobs follow these rules:

- Source folders must be platform keys that Batocera can run.
- One ROM per game, and game name and file name each at most 64 characters (the Joliet limit).
- Each game is written as `<key>/<game>/root`, `emu`, `rom` and the ROM file; `root` contains `disc`, `emu` contains the key, `rom` contains the file name.
- Loader jobs write to `<source folder name>-disc/` or `<source folder name>.iso` in the output folder.

Limits of the creator on Batocera:

- The ISO writer handles files under 4 GiB, up to 7 folders below the root, no symlinks, and names up to 64 characters. It writes plain ISO 9660 names plus Joliet names; Linux (and therefore Batocera) mounts the Joliet tree, so long names, spaces and non-ASCII characters are kept.
- `burn` needs `growisofs`, `xorriso`, `wodim` or `cdrecord`. Stock Batocera has none of them; write the ISO on another PC, or install one of those tools.
- RVZ output and Xbox ISO conversion are not included: Batocera's Dolphin is built without DolphinTool, and `extract-xiso` is not shipped.

## What was checked

Built and checked on a Linux PC (not on a Batocera device):

- Python files compile; the service script and `install.sh` pass `bash -n`; the ES config file is well-formed XML.
- Scanner `--once`: valid discs at different depths, a disc at a drive root, duplicate names, an unsupported platform key and a missing ROM file. Entries, qualifiers and log lines were correct, and a removed disc's entry was removed.
- Scanner `--daemon`: a new entry appeared after a marker change at a drive root; on SIGTERM the daemon removed its entries and logged the stop.
- Optical mount with stub `blkid`, `mount` and `umount` commands and a fake mount table (a temp folder stood in for `/media`): an `iso9660` disc and a `udf` disc were mounted read-only at `skydisc-sr0` and `skydisc-sr1` in that folder. A drive with no disc, a drive with a non-optical filesystem and a drive mounted by hand were left alone. A failed mount was logged once. An ejected disc, a removed drive and service stop unmounted the folder. A `--once` scan found the games on a mounted optical disc and wrote the entry, and a removed disc removed the entry. The daemon mounted a disc inserted while it was running, and removed the entry after an eject.
- Wrapper with a stub launcher: it passed the expected `-system psx -rom <disc>/<rom file>` arguments and the ES arguments through, and rejected a `rom` value pointing outside the disc folder.
- Creator `loader-folder` and `loader-iso`: folder layout, marker contents and ROM bytes were checked; the ISO was read back with the independent `pycdlib` library (Joliet names, Unicode names, empty file, multi-sector file, loader layout) and all contents matched.
- Creator `iso` on a folder with nested folders, spaces, Unicode and an empty file: all files read back correctly with `pycdlib`.
- Creator `chd`, `chd-to-iso`, `chd-to-cue` with a stub `chdman`: the correct modes (`createcd`, `createdvd`, `extractdvd`, `extractcd`) and arguments were passed. `burn` without `--yes` refused with the expected message.
- `install.sh` install and uninstall against a test `--userdata` folder: files, permissions, executable bits and cleanup were correct; the installed scanner ran.
- `install.sh` piped (`cat install.sh | sh -s -- --userdata DIR`, and with `bash`): tested against a local HTTP server and live from `https://theskysanctum.com/batocera-skydisc/install.sh` (GitHub Pages; the same file at `https://raw.githubusercontent.com/theskysanctum/batocera-skydisc/main/install.sh` returned HTTP 200). It downloaded the archive from GitHub, unpacked and installed the overlay into a test folder; the installed scanner and builder printed their help; piped uninstall removed the overlay files. A bad URL stopped with exit code 1. Without `--userdata` on a non-Batocera machine it refuses with a clear message.

Not checked, because no Batocera device was available: real boot service start/stop through `batocera-services` and `S99userservices`, EmulationStation showing the custom system and calling the wrapper, real `batocera-launch` and emulator runs, real drives and optical discs, real `chdman` conversions and real burning.
