"""Shared helpers for SkyDisc on Batocera.

The disc format (one game):

    <disc folder>/root   marker file; its content is not read
    <disc folder>/emu    one line: the platform key (psx, saturn, ...)
    <disc folder>/rom    one line: the ROM file, relative to the disc folder
    <disc folder>/<ROM>  the ROM itself

A SkySet is a folder with root and emu, but no rom marker. Every ROM file
directly in it is a game for that platform. EmulationStation shows those
games inside a folder named after the SkySet folder.

A drive is read whole: a disc or a SkySet can sit at the mount root or inside
folders. A bios/ folder at the mount root holds shared BIOS files for the
drives. The scanner checks the drives mounted under /media, and
batocera-launch starts the game.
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
    skyset: str = ''
    root: str = ''


def _folder_key(folder: str, platforms: dict[str, str]) -> str:
    """Check the root marker and emu file of a folder. Return its platform key."""
    if not is_regular_file(os.path.join(folder, MARKER)):
        raise DiscError('The root marker file is missing.')
    key = first_line(os.path.join(folder, EMU_FILE))
    if not key:
        raise DiscError('The emu file is missing or empty.')
    if key not in platforms:
        raise DiscError('"%s" is not a platform key that Batocera can run.' % key)
    return key


def resolve_disc(folder: str, platforms: dict[str, str], collection: str = '',
                 root: str = '') -> Disc:
    """Read and check one disc folder. Raise DiscError with a clear reason."""
    folder = os.path.realpath(os.path.abspath(folder))
    if not os.path.isdir(folder):
        raise DiscError('The disc folder is not there any more.')

    key = _folder_key(folder, platforms)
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
                collection=collection, root=root)


def resolve_set_game(folder: str, rom_name: str, platforms: dict[str, str], collection: str = '',
                     root: str = '') -> Disc:
    """Check one ROM file in a SkySet folder and return its game record."""
    folder = os.path.realpath(os.path.abspath(folder))
    if not os.path.isdir(folder):
        raise DiscError('The SkySet folder is not there any more.')

    key = _folder_key(folder, platforms)
    if (not rom_name or os.path.isabs(rom_name) or os.path.basename(rom_name) != rom_name
            or rom_name in ('.', '..') or rom_name.startswith('.')):
        raise DiscError('The rom file must name a file inside the SkySet folder.')

    rom_path = os.path.realpath(os.path.join(folder, rom_name))
    try:
        inside = os.path.commonpath([folder, rom_path]) == folder
    except ValueError:
        inside = False
    if not inside:
        raise DiscError('The rom file must stay inside the SkySet folder.')
    if not os.path.isfile(rom_path):
        raise DiscError('%s is not in the SkySet folder.' % rom_name)

    name = os.path.splitext(rom_name)[0] or rom_name
    return Disc(folder=folder, key=key, system=platforms[key], rom=rom_name, rom_path=rom_path,
                name=name, collection=collection, skyset=os.path.basename(folder) or 'SkySet',
                root=root)


def resolve_skyset(folder: str, platforms: dict[str, str], collection: str = '',
                   root: str = '') -> tuple[list[Disc], list[str]]:
    """Read a SkySet folder (root + emu, no rom marker) into game records.

    Return (games, problem lines). Raise DiscError when the folder itself is
    not valid or holds no ROM files.
    """
    folder = os.path.realpath(os.path.abspath(folder))
    if not os.path.isdir(folder):
        raise DiscError('The SkySet folder is not there any more.')

    key = _folder_key(folder, platforms)
    system = platforms[key]
    set_name = os.path.basename(folder) or 'SkySet'
    try:
        with os.scandir(folder) as iterator:
            entries = sorted(iterator, key=lambda entry: entry.name)
    except OSError as exc:
        raise DiscError('The SkySet folder cannot be read: %s' % (exc.strerror or exc))

    groups: dict[str, list[tuple[os.DirEntry, str, str]]] = {}
    for entry in entries:
        if entry.name.startswith('.') or entry.name in (MARKER, EMU_FILE, ROM_FILE):
            continue
        try:
            if not entry.is_file(follow_symlinks=True):
                continue
        except OSError:
            continue
        stem, extension = os.path.splitext(entry.name)
        if not stem:
            stem = entry.name
        groups.setdefault(stem.casefold(), []).append((entry, stem, extension.lower()))

    games: list[Disc] = []
    problems: list[str] = []
    for folded in sorted(groups):
        group = groups[folded]
        chosen = next((item for item in group if item[2] == '.cue'), group[0])
        entry, stem, extension = chosen
        if extension != '.cue':
            for other in group:
                if other is not chosen:
                    problems.append('%s has the same game name as %s; kept %s.'
                                    % (other[0].name, entry.name, entry.name))
        rom_path = os.path.realpath(entry.path)
        try:
            inside = os.path.commonpath([folder, rom_path]) == folder
        except ValueError:
            inside = False
        if not inside:
            problems.append('%s points outside the SkySet folder.' % entry.name)
            continue
        games.append(Disc(folder=folder, key=key, system=system, rom=entry.name,
                          rom_path=rom_path, name=stem, collection=collection, skyset=set_name,
                          root=root))

    if not games:
        raise DiscError('The SkySet has no ROM files.')
    return games, problems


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
        root = os.path.realpath(mount)
        for folder in iter_disc_folders(mount):
            relative = os.path.relpath(folder, mount)
            parent = '' if relative == '.' else os.path.dirname(relative)
            collection = '' if parent in ('', '.') else parent.replace(os.sep, ' / ')
            try:
                if os.path.exists(os.path.join(folder, ROM_FILE)):
                    discs.append(resolve_disc(folder, platforms, collection=collection, root=root))
                    continue
                games, problems = resolve_skyset(folder, platforms, collection=collection, root=root)
            except DiscError as exc:
                errors.append('%s: %s' % (folder, exc))
                continue
            discs.extend(games)
            errors.extend('%s: %s' % (folder, line) for line in problems)
    return discs, errors


def read_entry(path: str) -> dict:
    """Read one .skydisc entry file written by the scanner."""
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get('disc'), str) or not data['disc']:
        raise ValueError('not a SkyDisc disc entry')
    if 'rom' in data and (not isinstance(data['rom'], str) or not data['rom']):
        raise ValueError('not a SkyDisc SkySet entry')
    if 'root' in data and (not isinstance(data['root'], str) or not data['root']):
        raise ValueError('not a SkyDisc disc entry')
    return data
