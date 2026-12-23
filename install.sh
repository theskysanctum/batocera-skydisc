#!/bin/sh
# SkyDisc overlay installer for Batocera.
#
# Copies the overlay into /userdata, enables the skydisc_loader service and
# starts it. Run it on Batocera as root (over SSH, or from xterm).
#
# Local use (from a copy of this folder):
#   sh install.sh [install|uninstall] [--userdata DIR]
#
# One-line use (BUA and RGSX style; the script downloads the overlay from GitHub):
#   curl -fsSL https://theskysanctum.com/batocera-skydisc/install.sh | sh
#   curl -fsSL https://theskysanctum.com/batocera-skydisc/install.sh | sh -s -- uninstall
#
# --userdata DIR is for a test folder or a different Batocera userdata path.

set -u

# Where the piped installer gets the overlay. The GitHub archive has one top
# folder named <repo>-<branch>, then the folder this script lives in.
REPO_OWNER="${SKYDISC_REPO_OWNER:-theskysanctum}"
REPO_NAME="${SKYDISC_REPO_NAME:-batocera-skydisc}"
REPO_BRANCH="${SKYDISC_REPO_BRANCH:-main}"
REPO_SUBDIR="${SKYDISC_REPO_SUBDIR:-}"
ARCHIVE_URL="${SKYDISC_ARCHIVE_URL:-https://codeload.github.com/$REPO_OWNER/$REPO_NAME/tar.gz/refs/heads/$REPO_BRANCH}"

# extract-xiso (Xbox ISO tool): pinned release, downloaded into the overlay.
XISO_URL="${SKYDISC_EXTRACT_XISO_URL:-https://github.com/XboxDev/extract-xiso/releases/download/build-202609111233/extract-xiso_Linux.zip}"
XISO_SHA256="${SKYDISC_EXTRACT_XISO_SHA256:-c4b9fbf86b57c74d07fb643522740ae82034d8280ccde24528752cd1cb0b798d}"
SKIP_XISO="${SKYDISC_SKIP_XISO:-0}"

# EmulationStation themes: the built-in theme folder and its theme-set name.
# SKYDISC_THEMES_DIR is for tests on a machine without Batocera.
THEMES_DIR="${SKYDISC_THEMES_DIR:-/usr/share/emulationstation/themes}"
THEME_NAME="${SKYDISC_THEME_NAME:-es-theme-carbon}"

USERDATA="/userdata"
ACTION="install"
SERVICE="skydisc_loader"
TEMP_DIR=""
CUSTOM_USERDATA=0

usage() {
    echo "Usage: $0 [install|uninstall] [--userdata DIR]"
}

cleanup() {
    if [ -n "$TEMP_DIR" ] && [ -d "$TEMP_DIR" ]; then
        rm -rf "$TEMP_DIR"
    fi
}
trap cleanup 0 1 2 3 15

while [ $# -gt 0 ]; do
    case "$1" in
        install|uninstall)
            ACTION="$1"
            ;;
        --userdata)
            shift
            if [ $# -lt 1 ]; then usage; exit 2; fi
            USERDATA="$1"
            CUSTOM_USERDATA=1
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            usage
            exit 2
            ;;
    esac
    shift
done

echo "SkyDisc installer for Batocera"

# Find the overlay: next to this script, or in a fresh download when this script
# is piped to sh/bash (then $0 is the shell, so no overlay folder is found).
SCRIPT_DIR=""
if [ -n "${0:-}" ] && [ -f "$0" ]; then
    SCRIPT_DIR=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || SCRIPT_DIR=""
fi

if [ -n "$SCRIPT_DIR" ] && [ -d "$SCRIPT_DIR/overlay" ]; then
    OVERLAY="$SCRIPT_DIR/overlay"
else
    echo "Downloading the overlay from $ARCHIVE_URL ..."
    TEMP_DIR=$(mktemp -d 2>/dev/null) || TEMP_DIR=""
    if [ -z "$TEMP_DIR" ]; then
        TEMP_DIR="/tmp/skydisc-install.$$"
        mkdir -p "$TEMP_DIR" || { echo "ERROR: cannot make a temporary folder." >&2; exit 1; }
    fi
    archive="$TEMP_DIR/overlay.tar.gz"

    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 -o "$archive" "$ARCHIVE_URL" || {
            echo "ERROR: cannot download the overlay from $ARCHIVE_URL" >&2
            echo "Check the internet connection, or copy this folder to Batocera and run sh install.sh from it." >&2
            exit 1
        }
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$archive" "$ARCHIVE_URL" || {
            echo "ERROR: cannot download the overlay from $ARCHIVE_URL" >&2
            echo "Check the internet connection, or copy this folder to Batocera and run sh install.sh from it." >&2
            exit 1
        }
    else
        echo "ERROR: curl or wget is needed to download the overlay." >&2
        exit 1
    fi

    if ! command -v tar >/dev/null 2>&1; then
        echo "ERROR: tar is needed to unpack the overlay archive." >&2
        exit 1
    fi
    tar -xzf "$archive" -C "$TEMP_DIR" || { echo "ERROR: cannot unpack the overlay archive." >&2; exit 1; }

    if [ -n "$REPO_SUBDIR" ]; then
        OVERLAY="$TEMP_DIR/$REPO_NAME-$REPO_BRANCH/$REPO_SUBDIR/overlay"
    else
        OVERLAY="$TEMP_DIR/$REPO_NAME-$REPO_BRANCH/overlay"
    fi
    if [ ! -d "$OVERLAY" ]; then
        echo "ERROR: the downloaded archive has no overlay folder where expected." >&2
        exit 1
    fi
    echo "Downloaded."
fi

if [ "$CUSTOM_USERDATA" = 0 ] && [ ! -f /usr/share/batocera/batocera.version ]; then
    echo "ERROR: This installer is for Batocera. Run it on Batocera (SSH or xterm), or add --userdata DIR to install into a test folder." >&2
    exit 1
fi

if [ ! -d "$USERDATA" ] || [ ! -w "$USERDATA" ]; then
    echo "ERROR: $USERDATA is not writable. Run this as root on Batocera (ssh root@batocera)." >&2
    exit 1
fi

if [ ! -f /usr/bin/python3 ]; then
    echo "WARNING: /usr/bin/python3 was not found. Batocera needs it for the scanner, wrapper and builder." >&2
fi

on_batocera=0
if [ "$USERDATA" = "/userdata" ] && [ -x /usr/bin/batocera-services ]; then
    on_batocera=1
fi

es_reload() {
    # Best-effort: ask a running EmulationStation to reload its game lists.
    if command -v curl >/dev/null 2>&1; then
        idle="$(curl -s --connect-timeout 1 http://127.0.0.1:1234/isIdle 2>/dev/null || true)"
        case "$idle" in
            *true*) curl -s --connect-timeout 2 http://127.0.0.1:1234/reloadgames >/dev/null 2>&1 || true ;;
        esac
    fi
}

download_file() {
    url="$1"
    dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 -o "$dest" "$url"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$dest" "$url"
    else
        return 1
    fi
}

sha256_file() {
    file="$1"
    if command -v sha256sum >/dev/null 2>&1; then
        sum="$(sha256sum "$file" 2>/dev/null)" || return 1
        echo "${sum%% *}"
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$file"
    else
        return 1
    fi
}

zip_member() {
    # $1 zip file, $2 member name, $3 destination file
    python3 - "$1" "$2" "$3" <<'PYEOF'
import shutil, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive, archive.open(sys.argv[2]) as source, open(sys.argv[3], 'wb') as target:
    shutil.copyfileobj(source, target)
PYEOF
}

install_extract_xiso() {
    if [ "$SKIP_XISO" = 1 ]; then
        echo "extract-xiso download skipped (SKYDISC_SKIP_XISO=1)."
        return 0
    fi
    if ! command -v python3 >/dev/null 2>&1; then
        echo "WARNING: python3 was not found; extract-xiso was not installed." >&2
        return 0
    fi
    work="$USERDATA/system/skydisc/.xiso-download"
    rm -rf "$work"
    mkdir -p "$work" || return 0
    zip="$work/extract-xiso.zip"
    if ! download_file "$XISO_URL" "$zip"; then
        rm -rf "$work"
        echo "WARNING: cannot download extract-xiso from $XISO_URL" >&2
        echo "  The xiso jobs need it. Run install.sh again when the internet works." >&2
        return 0
    fi
    actual="$(sha256_file "$zip" || true)"
    if [ -z "$actual" ]; then
        rm -rf "$work"
        echo "WARNING: cannot check the extract-xiso download (no sha256sum or python3)." >&2
        return 0
    fi
    if [ "$actual" != "$XISO_SHA256" ]; then
        rm -rf "$work"
        echo "WARNING: the extract-xiso download has the wrong checksum; it was not installed." >&2
        return 0
    fi
    if ! zip_member "$zip" extract-xiso "$USERDATA/system/skydisc/bin/extract-xiso"; then
        rm -rf "$work"
        echo "WARNING: cannot unpack extract-xiso from the download." >&2
        return 0
    fi
    chmod 755 "$USERDATA/system/skydisc/bin/extract-xiso" || true
    mkdir -p "$USERDATA/system/skydisc/licenses" || true
    if zip_member "$zip" LICENSE.TXT "$USERDATA/system/skydisc/licenses/extract-xiso-LICENSE.TXT" 2>/dev/null; then
        chmod 644 "$USERDATA/system/skydisc/licenses/extract-xiso-LICENSE.TXT" || true
    fi
    rm -rf "$work"
    echo "extract-xiso installed."
}

check_chdman() {
    chdman=""
    for candidate in "${SKYDISC_CHDMAN:-}" /usr/bin/chdman /usr/bin/mame/chdman; do
        if [ -n "$candidate" ] && [ -x "$candidate" ]; then
            chdman="$candidate"
            break
        fi
    done
    if [ -z "$chdman" ]; then
        chdman="$(command -v chdman 2>/dev/null || true)"
    fi
    if [ -n "$chdman" ]; then
        echo "chdman: found at $chdman."
    else
        echo "WARNING: chdman was not found. Batocera usually ships it with MAME at /usr/bin/chdman. CHD jobs need it." >&2
    fi
}

cleanup_bios_leftovers() {
    # Remove BIOS files that a crashed or killed launch left behind.
    helper="$USERDATA/system/skydisc/lib/skydisc_bios.py"
    [ -f "$helper" ] || return 0
    command -v python3 >/dev/null 2>&1 || return 0
    SKYDISC_BIOS_DIR="$USERDATA/bios" \
    SKYDISC_BIOS_STATE="$USERDATA/system/skydisc/bios-state.json" \
        python3 "$helper" --cleanup >/dev/null 2>&1 || true
}

install_theme_logo() {
    # EmulationStation checks <system path>/theme.xml before any theme set.
    # The SkyDisc system path is /userdata/roms/skydisc, so a small theme.xml
    # there can include the built-in Carbon theme and set the SkyDisc logo.
    src_dir="$USERDATA/system/skydisc/theme"
    svg="$src_dir/skydisc.svg"
    if [ ! -f "$svg" ]; then
        echo "WARNING: the SkyDisc logo is missing from the overlay; the system theme was left unchanged." >&2
        return 0
    fi

    builtin="$THEMES_DIR/$THEME_NAME"
    roms="$USERDATA/roms/skydisc"
    target="$roms/theme.xml"

    # Remove the old wrapper from SkyDisc versions before this theme fix.
    old_wrapper="$USERDATA/system/configs/emulationstation/themes/$THEME_NAME"
    if [ -f "$old_wrapper/.skydisc-theme" ]; then
        rm -rf "$old_wrapper"
    fi

    if [ ! -f "$builtin/theme.xml" ]; then
        echo "WARNING: $builtin/theme.xml was not found; no SkyDisc system theme was installed." >&2
        return 0
    fi
    if [ -L "$target" ] || { [ -e "$target" ] && ! grep -q 'skydisc-system-theme' "$target" 2>/dev/null; }; then
        echo "WARNING: $target exists and was not made by SkyDisc; left unchanged." >&2
        return 0
    fi
    if ! command -v python3 >/dev/null 2>&1; then
        echo "WARNING: python3 was not found; no SkyDisc system theme was installed." >&2
        return 0
    fi
    if ! mkdir -p "$roms"; then
        echo "WARNING: cannot make $roms." >&2
        return 0
    fi
    temp="$roms/.theme.xml.skydisc-tmp"
    if python3 - "$builtin/theme.xml" "$temp" "$svg" "$builtin" <<'PYEOF'
import sys
import xml.etree.ElementTree as ET

source, target, logo, builtin = sys.argv[1:5]
builtin = builtin.rstrip('/')
parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
try:
    tree = ET.parse(source, parser=parser)
except Exception as exc:
    sys.stderr.write('cannot read %s: %s\n' % (source, exc))
    raise SystemExit(1)
root = tree.getroot()
if root.tag != 'theme':
    sys.stderr.write('%s has no theme tag\n' % source)
    raise SystemExit(1)
# Root-relative paths in the copied theme (includes and variables) must point
# at the read-only built-in theme folder, not at /userdata/roms/skydisc.
for element in root.iter():
    if not isinstance(element.tag, str):
        continue
    text = (element.text or '').strip()
    if text.startswith('./'):
        element.text = builtin + text[1:]
root.insert(0, ET.Comment(' skydisc-system-theme: made by SkyDisc; removed on uninstall. '))
view = ET.SubElement(root, 'view', {'name': 'system'})
image = ET.SubElement(view, 'image', {'name': 'logo'})
path = ET.SubElement(image, 'path')
path.text = logo
try:
    ET.indent(tree, space='  ')
except AttributeError:
    pass
tree.write(target, encoding='utf-8', xml_declaration=True)
PYEOF
    then
        chmod 644 "$temp" 2>/dev/null || true
        if mv -f "$temp" "$target" 2>/dev/null; then
            echo "System theme installed ($target)."
        else
            rm -f "$temp"
            echo "WARNING: cannot write $target." >&2
        fi
    else
        rm -f "$temp"
        echo "WARNING: cannot write $target." >&2
    fi
}

same_file() {
    [ -f "$1" ] && [ -f "$2" ] || return 1
    if command -v cmp >/dev/null 2>&1; then
        cmp -s "$1" "$2"
    else
        [ "$(sha256_file "$1" 2>/dev/null || true)" = "$(sha256_file "$2" 2>/dev/null || true)" ]
    fi
}

remove_logo_copy() {
    # $1 destination, $2 installed logo. Remove only an unchanged copy.
    dest="$1"
    src="$2"
    [ -f "$dest" ] && [ -f "$src" ] || return 0
    if same_file "$src" "$dest"; then
        rm -f "$dest"
    fi
}

uninstall_theme_logo() {
    src_dir="$USERDATA/system/skydisc/theme"
    target="$USERDATA/roms/skydisc/theme.xml"
    if [ -f "$target" ] && [ ! -L "$target" ] && grep -q 'skydisc-system-theme' "$target" 2>/dev/null; then
        rm -f "$target"
    fi
    wrapper="$USERDATA/system/configs/emulationstation/themes/$THEME_NAME"
    if [ -f "$wrapper/.skydisc-theme" ]; then
        rm -rf "$wrapper"
    fi
    # Remove unchanged logo copies made by SkyDisc versions before this fix.
    for theme_dir in "$USERDATA/themes"/*; do
        [ -d "$theme_dir" ] || continue
        for logos in "$theme_dir/art/logos" "$theme_dir/logos" "$theme_dir/images/logos"; do
            [ -d "$logos" ] || continue
            [ -L "$logos" ] && continue
            remove_logo_copy "$logos/skydisc.svg" "$src_dir/skydisc.svg"
            remove_logo_copy "$logos/skydisc-w.svg" "$src_dir/skydisc-w.svg"
        done
    done
}

install_overlay() {
    echo "Installing SkyDisc into $USERDATA ..."

    if [ "$on_batocera" = 1 ]; then
        /usr/bin/batocera-services stop "$SERVICE" >/dev/null 2>&1 || true
    fi

    mkdir -p "$USERDATA/system" "$USERDATA/system/services" \
             "$USERDATA/system/configs/emulationstation" "$USERDATA/roms/skydisc" || exit 1

    cleanup_bios_leftovers
    rm -rf "$USERDATA/system/skydisc"
    cp -a "$OVERLAY/system/skydisc" "$USERDATA/system/skydisc" || exit 1
    rm -rf "$USERDATA/system/skydisc/bin/__pycache__" "$USERDATA/system/skydisc/lib/__pycache__"
    chmod 755 "$USERDATA/system/skydisc/bin/skydisc-scan" \
              "$USERDATA/system/skydisc/bin/skydisc-launch" \
              "$USERDATA/system/skydisc/bin/skydisc-builder" \
              "$USERDATA/system/skydisc/bin/xorriso" || exit 1
    if [ -f "$USERDATA/system/skydisc/licenses/xorriso-NOTICE.txt" ]; then
        chmod 644 "$USERDATA/system/skydisc/licenses/xorriso-NOTICE.txt" || exit 1
    fi
    chmod 644 "$USERDATA/system/skydisc/lib/skydisc_common.py" \
              "$USERDATA/system/skydisc/lib/skydisc_optical.py" \
              "$USERDATA/system/skydisc/lib/skydisc_bios.py" \
              "$USERDATA/system/skydisc/lib/skydisc_iso.py" \
              "$USERDATA/system/skydisc/platforms.json" || exit 1

    cp -a "$OVERLAY/system/services/skydisc_loader" "$USERDATA/system/services/skydisc_loader" || exit 1
    chmod 755 "$USERDATA/system/services/skydisc_loader" || exit 1

    cp -a "$OVERLAY/system/configs/emulationstation/es_systems_skydisc.cfg" \
          "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg" || exit 1
    chmod 644 "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg" || exit 1

    install_theme_logo

    if [ -f "$OVERLAY/roms/skydisc/.keep" ]; then
        cp -a "$OVERLAY/roms/skydisc/.keep" "$USERDATA/roms/skydisc/.keep"
    fi

    if [ "$on_batocera" = 1 ]; then
        /usr/bin/batocera-services enable "$SERVICE" || exit 1
        /usr/bin/batocera-services start "$SERVICE" || exit 1
        es_reload
        echo "Service $SERVICE is enabled and started."
    else
        echo "Service registration skipped (not a running Batocera /userdata target)."
    fi

    install_extract_xiso
    check_chdman

    echo "Installed."
    echo "  Scanner:  $USERDATA/system/skydisc/bin/skydisc-scan"
    echo "  Launcher: $USERDATA/system/skydisc/bin/skydisc-launch"
    echo "  Builder:  $USERDATA/system/skydisc/bin/skydisc-builder"
    echo "  Burner:   $USERDATA/system/skydisc/bin/xorriso"
    echo "  Log:      /var/log/skydisc-loader.log"
    echo "If EmulationStation was busy, restart it or reboot so the SkyDisc system appears."
}

uninstall_overlay() {
    echo "Removing SkyDisc from $USERDATA ..."

    if [ "$on_batocera" = 1 ]; then
        /usr/bin/batocera-services stop "$SERVICE" >/dev/null 2>&1 || true
        /usr/bin/batocera-services disable "$SERVICE" >/dev/null 2>&1 || true
    fi

    # Release an optical disc mount left by the scanner.
    for mount_point in /media/skydisc-sr*; do
        if [ -d "$mount_point" ]; then
            umount "$mount_point" 2>/dev/null || umount -l "$mount_point" 2>/dev/null || true
            rmdir "$mount_point" 2>/dev/null || true
        fi
    done

    cleanup_bios_leftovers
    uninstall_theme_logo

    rm -f "$USERDATA/system/services/skydisc_loader"
    rm -f "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg"
    rm -rf "$USERDATA/system/skydisc"

    if [ -d "$USERDATA/roms/skydisc" ]; then
        rm -f "$USERDATA/roms/skydisc/.keep" "$USERDATA/roms/skydisc/"*.skydisc \
              "$USERDATA/roms/skydisc/.theme.xml.skydisc-tmp"
        rmdir "$USERDATA/roms/skydisc" 2>/dev/null || true
    fi

    es_reload
    echo "Removed. Builder output you made in other folders is untouched."
}

case "$ACTION" in
    install)
        install_overlay
        ;;
    uninstall)
        uninstall_overlay
        ;;
esac
