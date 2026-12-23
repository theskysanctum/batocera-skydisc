"""Shared helpers for SkyDisc on Batocera.

The disc format:

    <disc folder>/root   marker file; its content is not read
    <disc folder>/emu    one line: the platform key (psx, saturn, ...)
    <disc folder>/rom    one line: the ROM file, relative to the disc folder
    <disc folder>/<ROM>  the ROM itself

A drive is read whole: a disc can sit at the mount root or inside folders.
The scanner checks the drives mounted under /media, and batocera-launch starts
the game.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass

MARKER = 'root'
EMU_FILE = 'emu'
ROM_FILE = 'rom'
ENTRY_SUFFIX = '.skydisc'
MAX_DEPTH = 4
MAX_FOLDERS = 2000

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLATFORMS_FILE = os.path.join(APP_DIR, 'platforms.json')


class DiscError(Exception):
    """A disc folder is not valid, or names a platform Batocera cannot run."""


def log(message: str) -> None:
    """Append one line to the loader log. Never raise."""
    line = '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), message)
    target = os.environ.get('SKYDISC_LOG', '/var/log/skydisc-loader.log')
    if target in ('-', 'stderr'):
        try:
            sys.stderr.write(line)
        except OSError:
            pass
        return
    try:
        with open(target, 'a', encoding='utf-8') as handle:
            handle.write(line)
    except OSError:
        try:
            sys.stderr.write(line)
        except OSError:
            pass


def load_platforms() -> dict[str, str]:
    """Platform key -> Batocera system name."""
    with open(PLATFORMS_FILE, encoding='utf-8') as handle:
        data = json.load(handle)
    platforms = data.get('platforms', data) if isinstance(data, dict) else {}
    return {str(key): str(value) for key, value in platforms.items()}


def first_line(path: str) -> str:
    """The first non-empty line of a small text file, or '' when there is none."""
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            for line in handle:
                text = line.strip()
                if text:
                    return text
    except OSError:
        pass
    return ''


def is_regular_file(path: str) -> bool:
    return os.path.isfile(path)


def decode_mount_path(text: str) -> str:
    """Undo the octal escapes that /proc/mounts uses (\\040 is a space)."""
    return re.sub(r'\\([0-7]{3})', lambda match: chr(int(match.group(1), 8)), text)


def read_mounts() -> list[tuple[str, str, str]]:
    """(device, mount point, filesystem type) for every mounted filesystem.

    SKYDISC_PROC_MOUNTS names another mount table file; it is a test seam.
    """
    path = os.environ.get('SKYDISC_PROC_MOUNTS', '/proc/mounts')
    mounts: list[tuple[str, str, str]] = []
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            for line in handle:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mounts.append((parts[0], decode_mount_path(parts[1]), parts[2]))
    except OSError:
        pass
    return mounts


def media_base() -> str:
    """Folder where Batocera mounts drives. SKYDISC_MEDIA_BASE is a test seam."""
    return (os.environ.get('SKYDISC_MEDIA_BASE') or '/media').rstrip('/') or '/'


def find_media_roots() -> list[str]:
    """Mounted drives under /media (Batocera's storage manager mounts there).

    SKYDISC_MEDIA_ROOT names one folder instead; it is a test seam, not a setting.
    """
    fixed = os.environ.get('SKYDISC_MEDIA_ROOT', '').strip()
    if fixed:
        path = os.path.abspath(os.path.expanduser(fixed))
        return [path] if os.path.isdir(path) else []

    base = media_base()
    roots = set()
    for _device, mount, _fstype in read_mounts():
        if mount == base or not mount.startswith(base + '/'):
            continue
        if os.path.isdir(mount):
            roots.add(mount)
    return sorted(roots)


@dataclass(frozen=True)
class Disc:
    """One valid disc folder."""

    folder: str
    key: str
    system: str
    rom: str
    rom_path: str
    name: str
    collection: str = ''


def resolve_disc(folder: str, platforms: dict[str, str], collection: str = '') -> Disc:
    """Read and check one disc folder. Raise DiscError with a clear reason."""
    folder = os.path.realpath(os.path.abspath(folder))
    if not os.path.isdir(folder):
        raise DiscError('The disc folder is not there any more.')

    if not is_regular_file(os.path.join(folder, MARKER)):
        raise DiscError('The root marker file is missing.')

    key = first_line(os.path.join(folder, EMU_FILE))
    if not key:
        raise DiscError('The emu file is missing or empty.')
    if key not in platforms:
        raise DiscError('"%s" is not a platform key that Batocera can run.' % key)
    system = platforms[key]

    rom = first_line(os.path.join(folder, ROM_FILE))
    if not rom:
        raise DiscError('The rom file is missing or empty.')
    if os.path.isabs(rom):
        raise DiscError('The rom file must name a file inside the disc folder.')

    rom_path = os.path.realpath(os.path.join(folder, rom))
    try:
        inside = os.path.commonpath([folder, rom_path]) == folder
    except ValueError:
        inside = False
    if not inside or rom_path == folder:
        raise DiscError('The rom file must stay inside the disc folder.')
    if not os.path.isfile(rom_path):
        raise DiscError('%s is not in the disc folder.' % rom)

    name = os.path.basename(folder) or 'disc'
    return Disc(folder=folder, key=key, system=system, rom=rom, rom_path=rom_path, name=name,
                collection=collection)


def iter_disc_folders(root: str):
    """Yield every folder under root that carries the root marker.

    Stops four folders down and after 2,000 folders, so a big drive stays
    quick. Hidden folders and symlinks are skipped.
    """
    budget = MAX_FOLDERS

    def walk(folder: str, depth: int):
        nonlocal budget
        if budget <= 0:
            return
        budget -= 1

        if is_regular_file(os.path.join(folder, MARKER)):
            yield folder

        if depth >= MAX_DEPTH:
            return
        try:
            with os.scandir(folder) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError:
            return
        for entry in entries:
            if budget <= 0:
                return
            if entry.name.startswith('.'):
                continue
            try:
                if not entry.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            yield from walk(entry.path, depth + 1)

    yield from walk(root, 0)


def scan_media(platforms: dict[str, str] | None = None) -> tuple[list[Disc], list[str]]:
    """Return (valid discs, problem lines) for every mounted drive under /media."""
    if platforms is None:
        platforms = load_platforms()
    discs: list[Disc] = []
    errors: list[str] = []
    for mount in find_media_roots():
        for folder in iter_disc_folders(mount):
            relative = os.path.relpath(folder, mount)
            parent = '' if relative == '.' else os.path.dirname(relative)
            collection = '' if parent in ('', '.') else parent.replace(os.sep, ' / ')
            try:
                discs.append(resolve_disc(folder, platforms, collection=collection))
            except DiscError as exc:
                errors.append('%s: %s' % (folder, exc))
    return discs, errors


def read_entry(path: str) -> dict:
    """Read one .skydisc entry file written by the scanner."""
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get('disc'), str) or not data['disc']:
        raise ValueError('not a SkyDisc disc entry')
    return data
