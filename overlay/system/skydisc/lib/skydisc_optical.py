"""Optical disc automount for SkyDisc.

Batocera's storage manager mounts USB, SD and NVMe drives under /media, but it
has no rule for optical drives (/dev/sr*). This module mounts a data CD or DVD
that carries a filesystem read-only under /media, so the scanner can read a
burned loader disc without a manual mount. It unmounts the disc when the disc
is gone or when the service stops.

Test seams (environment variables):
  SKYDISC_OPTICAL_GLOB        device pattern, default /dev/sr*
  SKYDISC_OPTICAL_MOUNT_BASE  folder for mount points, default /media
  SKYDISC_PROC_MOUNTS         mount table file, default /proc/mounts
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess

from skydisc_common import log, media_base, read_mounts

DEFAULT_GLOB = '/dev/sr*'
MOUNT_PREFIX = 'skydisc-'
OPTICAL_TYPES = ('iso9660', 'udf')
TOOL_DIRS = ('/sbin', '/usr/sbin', '/bin', '/usr/bin')

_reported: dict[str, str] = {}


def _mount_base() -> str:
    return (os.environ.get('SKYDISC_OPTICAL_MOUNT_BASE') or media_base()).rstrip('/') or '/'


def _devices() -> list[str]:
    pattern = os.environ.get('SKYDISC_OPTICAL_GLOB') or DEFAULT_GLOB
    return sorted(path for path in glob.glob(pattern) if os.path.exists(path))


def _tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for folder in TOOL_DIRS:
        candidate = os.path.join(folder, name)
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def _run(command: list[str], timeout: int = 20) -> tuple[int, str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    lines = (result.stdout or '').strip().splitlines()
    if lines:
        return result.returncode, lines[0].strip()
    return result.returncode, (result.stderr or '').strip()


def blkid_value(device: str, tag: str) -> str:
    """One blkid tag of a device (TYPE, LABEL, ...), or '' when there is no disc."""
    blkid = _tool('blkid')
    if not blkid:
        return ''
    code, out = _run([blkid, '-o', 'value', '-s', tag, device], timeout=15)
    if code != 0:
        return ''
    return out.strip()


def _mount_point(base: str, device: str) -> str:
    return os.path.join(base, MOUNT_PREFIX + os.path.basename(device))


def _ours(mount: str, base: str) -> bool:
    return os.path.dirname(mount) == base and os.path.basename(mount).startswith(MOUNT_PREFIX)


def _unmount(mount: str) -> bool:
    umount = _tool('umount')
    if not umount:
        log('optical: umount was not found')
        return False
    code, message = _run([umount, mount])
    if code != 0:
        code, message = _run([umount, '-l', mount])
    try:
        os.rmdir(mount)
    except OSError:
        pass
    if code == 0:
        return True
    log('optical: cannot unmount %s: %s' % (mount, message or 'umount failed'))
    return False


def _check_drive(device: str, base: str, mounts: list[tuple[str, str, str]]) -> bool:
    mountpoint = _mount_point(base, device)
    ours = any(mount == mountpoint for _dev, mount, _fs in mounts)
    elsewhere = any(dev == device and mount != mountpoint for dev, mount, _fs in mounts)
    if elsewhere:
        # The user mounted this drive by hand. Leave it alone.
        return False

    fstype = blkid_value(device, 'TYPE')
    if fstype in OPTICAL_TYPES:
        if ours:
            _reported.pop(device, None)
            return False
        try:
            os.makedirs(base, exist_ok=True)
            os.makedirs(mountpoint, exist_ok=True)
        except OSError as exc:
            log('optical: cannot make the mount folder %s: %s' % (mountpoint, exc))
            return False
        mount = _tool('mount')
        if not mount:
            log('optical: mount was not found')
            return False
        code, message = _run([mount, '-t', fstype, '-o', 'ro,nosuid,nodev', device, mountpoint])
        if code == 0:
            _reported.pop(device, None)
            log('optical: mounted %s (%s) at %s' % (device, fstype, mountpoint))
            return True
        text = 'optical: cannot mount %s at %s: %s' % (device, mountpoint, message or 'mount failed')
        if _reported.get(device) != text:
            _reported[device] = text
            log(text)
        try:
            os.rmdir(mountpoint)
        except OSError:
            pass
        return False

    _reported.pop(device, None)
    if ours and _unmount(mountpoint):
        log('optical: unmounted %s (no disc or no filesystem)' % mountpoint)
        return True
    return False


def ensure_optical() -> bool:
    """Mount inserted data discs and unmount removed ones. True on a change."""
    base = _mount_base()
    devices = _devices()
    mounts = read_mounts()
    changed = False

    for device in devices:
        if _check_drive(device, base, mounts):
            changed = True

    # A drive that went away, with a mount left behind.
    for device, mount, _fstype in mounts:
        if not _ours(mount, base) or device in devices:
            continue
        if _unmount(mount):
            log('optical: unmounted %s (%s is gone)' % (mount, device))
            changed = True
    return changed


def release_optical() -> int:
    """Unmount every SkyDisc optical mount (service stop). Return the count."""
    base = _mount_base()
    count = 0
    for _device, mount, _fstype in read_mounts():
        if not _ours(mount, base):
            continue
        if _unmount(mount):
            count += 1
    _reported.clear()
    return count
