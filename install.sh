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

install_overlay() {
    echo "Installing SkyDisc into $USERDATA ..."

    if [ "$on_batocera" = 1 ]; then
        /usr/bin/batocera-services stop "$SERVICE" >/dev/null 2>&1 || true
    fi

    mkdir -p "$USERDATA/system" "$USERDATA/system/services" \
             "$USERDATA/system/configs/emulationstation" "$USERDATA/roms" || exit 1

    rm -rf "$USERDATA/system/skydisc"
    cp -a "$OVERLAY/system/skydisc" "$USERDATA/system/skydisc" || exit 1
    rm -rf "$USERDATA/system/skydisc/bin/__pycache__" "$USERDATA/system/skydisc/lib/__pycache__"
    chmod 755 "$USERDATA/system/skydisc/bin/skydisc-scan" \
              "$USERDATA/system/skydisc/bin/skydisc-launch" \
              "$USERDATA/system/skydisc/bin/skydisc-builder" || exit 1
    chmod 644 "$USERDATA/system/skydisc/lib/skydisc_common.py" \
              "$USERDATA/system/skydisc/lib/skydisc_optical.py" \
              "$USERDATA/system/skydisc/lib/skydisc_iso.py" \
              "$USERDATA/system/skydisc/platforms.json" || exit 1

    cp -a "$OVERLAY/system/services/skydisc_loader" "$USERDATA/system/services/skydisc_loader" || exit 1
    chmod 755 "$USERDATA/system/services/skydisc_loader" || exit 1

    cp -a "$OVERLAY/system/configs/emulationstation/es_systems_skydisc.cfg" \
          "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg" || exit 1
    chmod 644 "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg" || exit 1

    mkdir -p "$USERDATA/roms/skydisc"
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

    echo "Installed."
    echo "  Scanner:  $USERDATA/system/skydisc/bin/skydisc-scan"
    echo "  Launcher: $USERDATA/system/skydisc/bin/skydisc-launch"
    echo "  Builder:  $USERDATA/system/skydisc/bin/skydisc-builder"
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

    rm -f "$USERDATA/system/services/skydisc_loader"
    rm -f "$USERDATA/system/configs/emulationstation/es_systems_skydisc.cfg"
    rm -rf "$USERDATA/system/skydisc"

    if [ -d "$USERDATA/roms/skydisc" ]; then
        rm -f "$USERDATA/roms/skydisc/.keep" "$USERDATA/roms/skydisc/"*.skydisc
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
