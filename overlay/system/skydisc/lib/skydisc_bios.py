"""BIOS helpers for SkyDisc on Batocera.

A disc root can hold a bios/ folder. At launch, read the expected BIOS paths
for the game's Batocera system from /usr/bin/batocera-systems. Copy a BIOS
file only when the target in /userdata/bios is missing. Record the copied
files, then remove only those files after the game exits.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import sys

from skydisc_common import log

DEFAULT_BIOS_DIR = '/userdata/bios'
DEFAULT_STATE_FILE = '/userdata/system/skydisc/bios-state.json'
DEFAULT_SYSTEMS_FILE = '/usr/bin/batocera-systems'


class BiosError(Exception):
    """batocera-systems cannot be read, or has no usable BIOS list."""


def bios_dir() -> str:
    return os.environ.get('SKYDISC_BIOS_DIR') or DEFAULT_BIOS_DIR


def state_file() -> str:
    return os.environ.get('SKYDISC_BIOS_STATE') or DEFAULT_STATE_FILE


def systems_file() -> str:
    return os.environ.get('SKYDISC_BATOCERA_SYSTEMS') or DEFAULT_SYSTEMS_FILE


def load_systems() -> dict:
    """Load the systems table from batocera-systems without running its CLI."""
    path = systems_file()
    if not os.path.isfile(path):
        raise BiosError('batocera-systems was not found at %s.' % path)
    loader = importlib.machinery.SourceFileLoader('_skydisc_batocera_systems', path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None or spec.loader is None:
        raise BiosError('cannot load batocera-systems from %s.' % path)
    module = importlib.util.module_from_spec(spec)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(module)
    except (Exception, SystemExit) as exc:
        raise BiosError('cannot read batocera-systems at %s: %s' % (path, exc))
    systems = getattr(module, 'systems', None)
    if not isinstance(systems, dict):
        raise BiosError('batocera-systems at %s has no systems list.' % path)
    return systems


def _safe_relative(path: object) -> bool:
    if not isinstance(path, str) or not path or path.startswith('/') or '\x00' in path:
        return False
    return all(part not in ('', '.', '..') for part in path.split('/'))


def expected_bios_paths(system: str) -> list[str]:
    """Relative paths under /userdata/bios for one Batocera system."""
    systems = load_systems()
    entry = systems.get(system)
    if not isinstance(entry, dict):
        return []
    entries = entry.get('biosFiles', [])
    if not isinstance(entries, list):
        return []
    paths: list[str] = []
    seen: set[str] = set()
    for item in entries:
        if not isinstance(item, dict):
            continue
        raw = item.get('file')
        if not isinstance(raw, str) or not raw.startswith('bios/'):
            continue
        relative = raw[len('bios/'):]
        if not _safe_relative(relative) or relative in seen:
            continue
        seen.add(relative)
        paths.append(relative)
    return paths


def _read_state(path: str) -> dict | None:
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    files = data.get('files', [])
    dirs = data.get('dirs', [])
    if not isinstance(files, list) or not isinstance(dirs, list):
        return None
    return {
        'files': [item for item in files if _safe_relative(item)],
        'dirs': [item for item in dirs if _safe_relative(item)],
    }


def _remove_entries(state: dict, target_dir: str) -> int:
    removed = 0
    for relative in state.get('files', []):
        if not _safe_relative(relative):
            continue
        path = os.path.join(target_dir, *relative.split('/'))
        try:
            if os.path.isfile(path) and not os.path.islink(path):
                os.remove(path)
                removed += 1
        except OSError as exc:
            log('bios: cannot remove %s: %s' % (path, exc))
    dirs = sorted(set(state.get('dirs', [])), key=lambda item: (item.count('/'), item), reverse=True)
    for relative in dirs:
        if not _safe_relative(relative):
            continue
        path = os.path.join(target_dir, *relative.split('/'))
        try:
            os.rmdir(path)
        except OSError:
            pass
    return removed


def _save_state(state: dict, path: str) -> bool:
    parent = os.path.dirname(path)
    temporary = path + '.tmp'
    try:
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(temporary, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(state, handle, ensure_ascii=False)
            handle.write('\n')
        os.replace(temporary, path)
        return True
    except OSError as exc:
        log('bios: cannot save the BIOS list %s: %s' % (path, exc))
        try:
            os.remove(temporary)
        except OSError:
            pass
        return False


def cleanup_saved(state_path: str | None = None, target_dir: str | None = None) -> int:
    """Remove files copied by a run that did not reach its cleanup."""
    path = state_path or state_file()
    target = target_dir or bios_dir()
    if not os.path.lexists(path):
        return 0
    state = _read_state(path)
    removed = _remove_entries(state, target) if state is not None else 0
    if state is None:
        log('bios: ignored a bad BIOS list at %s.' % path)
    try:
        os.remove(path)
    except OSError as exc:
        log('bios: cannot remove the BIOS list %s: %s' % (path, exc))
    if removed:
        log('bios: removed %d copied BIOS file(s)' % removed)
    return removed


def cleanup_bios(state: dict | None, state_path: str | None = None,
                 target_dir: str | None = None) -> int:
    """Remove the files copied for one launch and its list file."""
    if not state:
        return 0
    path = state_path or state_file()
    target = target_dir or bios_dir()
    removed = _remove_entries(state, target)
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        log('bios: cannot remove the BIOS list %s: %s' % (path, exc))
    if removed:
        log('bios: removed %d copied BIOS file(s)' % removed)
    return removed


def _ensure_parent(relative: str, target_dir: str, created_dirs: list[str]) -> bool:
    current = target_dir
    for part in relative.split('/')[:-1]:
        current = os.path.join(current, part)
        if os.path.islink(current):
            return False
        if os.path.isdir(current):
            continue
        if os.path.lexists(current):
            return False
        try:
            os.mkdir(current)
        except FileExistsError:
            if os.path.islink(current) or not os.path.isdir(current):
                return False
            continue
        except OSError as exc:
            log('bios: cannot make %s: %s' % (current, exc))
            return False
        created_dirs.append(os.path.relpath(current, target_dir).replace(os.sep, '/'))
    return True


def copy_bios_files(system: str, disc_root: str, target_dir: str | None = None,
                    state_path: str | None = None) -> dict | None:
    """Copy missing BIOS files for system from <disc_root>/bios.

    Never replace a file that exists. Return the state of the copied files,
    or None when nothing was copied.
    """
    target = target_dir or bios_dir()
    list_path = state_path or state_file()
    source_root = os.path.join(disc_root, 'bios')
    if os.path.islink(source_root) or not os.path.isdir(source_root):
        return None

    try:
        expected = expected_bios_paths(system)
    except BiosError as exc:
        log('bios: %s' % exc)
        return None
    if not expected:
        return None
    source_real = os.path.realpath(source_root)

    files: list[str] = []
    dirs: list[str] = []
    for relative in expected:
        parts = relative.split('/')
        source = os.path.join(source_root, *parts)
        try:
            real = os.path.realpath(source)
            if os.path.commonpath([source_real, real]) != source_real:
                log('bios: ignored %s: it points outside the disc bios folder.' % relative)
                continue
        except (OSError, ValueError):
            continue
        if not os.path.isfile(real):
            continue
        dest = os.path.join(target, *parts)
        if os.path.lexists(dest):
            continue
        if not os.path.isdir(target):
            try:
                os.makedirs(target, exist_ok=True)
            except OSError as exc:
                log('bios: cannot make %s: %s' % (target, exc))
                break
        if not _ensure_parent(relative, target, dirs):
            log('bios: skipped %s: its folder in %s is not usable.' % (relative, target))
            continue
        try:
            with open(real, 'rb') as src_handle, open(dest, 'xb') as dst_handle:
                shutil.copyfileobj(src_handle, dst_handle)
        except FileExistsError:
            continue
        except OSError as exc:
            try:
                os.remove(dest)
            except OSError:
                pass
            log('bios: cannot copy %s: %s' % (relative, exc))
            continue
        try:
            os.chmod(dest, 0o644)
        except OSError:
            pass
        files.append(relative)

    if not files:
        for relative in sorted(set(dirs), key=lambda item: (item.count('/'), item), reverse=True):
            try:
                os.rmdir(os.path.join(target, *relative.split('/')))
            except OSError:
                pass
        return None

    state = {'files': files, 'dirs': dirs}
    if not _save_state(state, list_path):
        _remove_entries(state, target)
        return None
    log('bios: copied %d file(s) for %s into %s' % (len(files), system, target))
    return state


def main() -> int:
    parser = argparse.ArgumentParser(
        prog='skydisc_bios',
        description='Remove BIOS files that SkyDisc copied for a game that did not clean up.')
    parser.add_argument('--cleanup', action='store_true', help='remove files listed in the BIOS state file')
    args = parser.parse_args()
    if args.cleanup:
        cleanup_saved()
        return 0
    parser.print_help()
    return 0


if __name__ == '__main__':
    sys.exit(main())
