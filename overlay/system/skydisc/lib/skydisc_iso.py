"""Build an ISO 9660 + Joliet image from a folder with only the Python stdlib.

Batocera does not ship mkisofs/xorriso, so the SkyDisc builder carries its own
writer for the loader discs it makes. The image has a Primary Volume Descriptor
(short ISO 9660 level 1 names) and a Joliet Supplementary Volume Descriptor
(UCS-2 names up to 64 characters), which Linux mounts by default.

Not supported: files over 4 GiB, more than 7 folders under the root, symlinks.
"""

from __future__ import annotations

import os
import re
import struct
import time
from dataclasses import dataclass, field

SECTOR = 2048
MAX_JOLIET_NAME = 64          # characters (128 bytes of UCS-2)
MAX_DIR_DEPTH = 7             # folders below the root (ISO 9660 has 8 levels with the root)
MAX_FILE_SIZE = 0xFFFFFFFF    # the 32-bit data length field
DCHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')


class IsoError(Exception):
    pass


@dataclass
class IsoFile:
    name: str
    path: str
    size: int
    extent: int = 0
    iso_id: str = ''


@dataclass
class IsoDir:
    name: str
    depth: int
    parent: 'IsoDir | None' = None
    dirs: list['IsoDir'] = field(default_factory=list)
    files: list[IsoFile] = field(default_factory=list)
    iso_name: str = ''
    iso_extent: int = 0
    iso_size: int = 0
    joliet_extent: int = 0
    joliet_size: int = 0
    pt_index: int = 0


def sanitize_label(text: str) -> str:
    """A volume label ISO 9660 accepts: A-Z, 0-9 and _, at most 32 characters."""
    cleaned = re.sub(r'[^A-Z0-9_]+', '_', str(text or '').upper())
    cleaned = re.sub(r'_+', '_', cleaned).strip('_')
    return cleaned[:32] or 'SKYDISC'


def _check_name(name: str, where: str) -> None:
    if name in ('', '.', '..'):
        raise IsoError('Invalid name %r in %s.' % (name, where))
    if any(ord(char) > 0xFFFF for char in name):
        raise IsoError('Name %r has a character that Joliet cannot store.' % name)
    if len(name) > MAX_JOLIET_NAME:
        raise IsoError('Name %r is over %d characters; Joliet cannot hold it.' % (name, MAX_JOLIET_NAME))
    try:
        name.encode('utf-16-be')
    except UnicodeEncodeError:
        raise IsoError('Name %r cannot be stored in Joliet.' % name)


def _build_tree(source: str) -> IsoDir:
    source = os.path.abspath(source)
    if not os.path.isdir(source):
        raise IsoError('That source folder is not there any more.')
    root = IsoDir(name='', depth=0)

    def walk(path: str, node: IsoDir, depth: int) -> None:
        try:
            with os.scandir(path) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError as exc:
            raise IsoError('Cannot read folder %s: %s' % (path, exc.strerror or exc))
        for entry in entries:
            name = entry.name
            full = entry.path
            _check_name(name, path)
            try:
                if entry.is_symlink():
                    raise IsoError('Symbolic links cannot go into an ISO: %s' % full)
                if entry.is_dir(follow_symlinks=False):
                    if depth + 1 > MAX_DIR_DEPTH:
                        raise IsoError('Too many folder levels below the root at %s; '
                                       'ISO 9660 allows %d.' % (full, MAX_DIR_DEPTH))
                    child = IsoDir(name=name, depth=depth + 1, parent=node)
                    node.dirs.append(child)
                    walk(full, child, depth + 1)
                elif entry.is_file(follow_symlinks=False):
                    size = entry.stat(follow_symlinks=False).st_size
                    if size > MAX_FILE_SIZE:
                        raise IsoError('%s is larger than 4 GiB; ISO 9660 cannot hold it.' % full)
                    node.files.append(IsoFile(name=name, path=full, size=size))
                else:
                    raise IsoError('Special files cannot go into an ISO: %s' % full)
            except OSError as exc:
                raise IsoError('Cannot read %s: %s' % (full, exc.strerror or exc))

    walk(source, root, 0)
    return root


def _iso_d_char(text: str) -> str:
    return ''.join(char for char in text.upper() if char in DCHARS)


def _assign_names(node: IsoDir) -> None:
    """Give every entry a short, unique ISO 9660 level 1 name for the PVD tree."""
    used_dirs: set[str] = set()
    for child in node.dirs:
        base = _iso_d_char(child.name)[:8] or '_'
        candidate = base
        number = 1
        while candidate in used_dirs:
            suffix = str(number)
            candidate = base[:8 - len(suffix)] + suffix
            if not candidate:
                candidate = suffix
            number += 1
        used_dirs.add(candidate)
        child.iso_name = candidate

    used_files: set[str] = set()
    for item in node.files:
        if '.' in item.name:
            stem, extension = item.name.rsplit('.', 1)
        else:
            stem, extension = item.name, ''
        stem_iso = _iso_d_char(stem)[:8] or '_'
        ext_iso = _iso_d_char(extension)[:3]
        candidate_stem = stem_iso
        number = 1
        while True:
            candidate = '%s.%s;1' % (candidate_stem, ext_iso)
            if candidate.upper() not in used_files:
                break
            suffix = str(number)
            candidate_stem = stem_iso[:8 - len(suffix)] + suffix
            if not candidate_stem:
                candidate_stem = suffix
            number += 1
        used_files.add(candidate.upper())
        item.iso_id = candidate

    for child in node.dirs:
        _assign_names(child)


def _bfs(root: IsoDir) -> list[IsoDir]:
    ordered = [root]
    index = 0
    while index < len(ordered):
        ordered.extend(ordered[index].dirs)
        index += 1
    return ordered


def _both16(value: int) -> bytes:
    return struct.pack('<H', value) + struct.pack('>H', value)


def _both32(value: int) -> bytes:
    return struct.pack('<I', value) + struct.pack('>I', value)


def _datetime7(now: time.struct_time) -> bytes:
    year = max(0, min(255, now.tm_year - 1900))
    return bytes([year, now.tm_mon, now.tm_mday, now.tm_hour, now.tm_min, min(59, now.tm_sec), 0])


def _datetime17(now: time.struct_time) -> bytes:
    stamp = time.strftime('%Y%m%d%H%M%S', now) + '00'
    return stamp.encode('ascii') + b'\x00'


def _record_extent(node, kind: str) -> int:
    if isinstance(node, IsoDir):
        return node.iso_extent if kind == 'pvd' else node.joliet_extent
    return node.extent


def _record_size(node, kind: str) -> int:
    if isinstance(node, IsoDir):
        return node.iso_size if kind == 'pvd' else node.joliet_size
    return node.size


def _record_length(identifier: bytes) -> int:
    padding = 1 if len(identifier) % 2 == 0 else 0
    return 33 + len(identifier) + padding


def _make_record(extent: int, size: int, is_dir: bool, identifier: bytes, dt7: bytes) -> bytes:
    padding = b'\x00' if len(identifier) % 2 == 0 else b''
    length = _record_length(identifier)
    flags = 0x02 if is_dir else 0x00
    head = (bytes([length, 0]) + _both32(extent) + _both32(size) + dt7
            + bytes([flags, 0, 0]) + _both16(1) + bytes([len(identifier)]))
    return head + identifier + padding


def _dir_entries(node: IsoDir, kind: str):
    """(is_dir, identifier, target) for one directory: '.', '..', folders, files."""
    entries = [(True, b'\x00', node)]
    parent = node.parent if node.parent is not None else node
    entries.append((True, b'\x01', parent))
    for child in node.dirs:
        if kind == 'pvd':
            identifier = child.iso_name.encode('ascii')
        else:
            identifier = child.name.encode('utf-16-be')
        entries.append((True, identifier, child))
    for item in node.files:
        if kind == 'pvd':
            identifier = item.iso_id.encode('ascii')
        else:
            identifier = (item.name + ';1').encode('utf-16-be')
        entries.append((False, identifier, item))
    return entries


def _pack_directory(node: IsoDir, kind: str) -> tuple[list[int], int]:
    """Offsets of each record (records never cross a sector) and padded size."""
    offsets: list[int] = []
    position = 0
    for _is_dir, identifier, _target in _dir_entries(node, kind):
        length = _record_length(identifier)
        if position % SECTOR + length > SECTOR:
            position += SECTOR - (position % SECTOR)
        offsets.append(position)
        position += length
    if position % SECTOR:
        position += SECTOR - (position % SECTOR)
    return offsets, position


def _render_directory(node: IsoDir, kind: str, dt7: bytes) -> bytes:
    offsets, total = _pack_directory(node, kind)
    data = bytearray(total)
    for index, (is_dir, identifier, target) in enumerate(_dir_entries(node, kind)):
        record = _make_record(_record_extent(target, kind), _record_size(target, kind), is_dir,
                              identifier, dt7)
        offset = offsets[index]
        data[offset:offset + len(record)] = record
    return bytes(data)


def _path_table_size(dirs: list[IsoDir], kind: str) -> int:
    size = 0
    for node in dirs:
        if node.parent is None:
            identifier = b'\x00'
        elif kind == 'pvd':
            identifier = node.iso_name.encode('ascii')
        else:
            identifier = node.name.encode('utf-16-be')
        size += 8 + len(identifier) + (1 if len(identifier) % 2 == 1 else 0)
    return size


def _path_table(dirs: list[IsoDir], kind: str, big_endian: bool) -> bytes:
    fmt = '>' if big_endian else '<'
    out = bytearray()
    for node in dirs:
        if node.parent is None:
            identifier = b'\x00'
            parent_index = 1
        elif kind == 'pvd':
            identifier = node.iso_name.encode('ascii')
            parent_index = node.parent.pt_index
        else:
            identifier = node.name.encode('utf-16-be')
            parent_index = node.parent.pt_index
        if len(identifier) > 255:
            raise IsoError('A folder name is too long for the ISO path table.')
        padding = b'\x00' if len(identifier) % 2 == 1 else b''
        out += bytes([len(identifier), 0])
        out += struct.pack(fmt + 'I', _record_extent(node, kind))
        out += struct.pack(fmt + 'H', parent_index)
        out += identifier + padding
    return bytes(out)


def _volume_descriptor(kind: str, root: IsoDir, label: str, total_sectors: int,
                       path_table_size: int, l_lba: int, m_lba: int,
                       dt7: bytes, dt17: bytes) -> bytes:
    desc = bytearray(SECTOR)
    desc[0] = 1 if kind == 'pvd' else 2
    desc[1:6] = b'CD001'
    desc[6] = 1
    desc[8:40] = b' ' * 32
    desc[40:72] = label.encode('ascii')[:32].ljust(32, b' ')
    desc[80:88] = _both32(total_sectors)
    if kind == 'joliet':
        desc[88:91] = b'%/E'
    desc[120:124] = _both16(1)
    desc[124:128] = _both16(1)
    desc[128:132] = _both16(SECTOR)
    desc[132:140] = _both32(path_table_size)
    desc[140:144] = struct.pack('<I', l_lba)
    desc[144:148] = struct.pack('<I', 0)
    desc[148:152] = struct.pack('>I', m_lba)
    desc[152:156] = struct.pack('>I', 0)
    root_record = _make_record(_record_extent(root, kind), _record_size(root, kind), True,
                               b'\x00', dt7)
    desc[156:190] = root_record
    for offset, length, text in ((190, 128, ''), (318, 128, ''), (446, 128, ''),
                                 (574, 128, 'SKYDISC BUILDER'), (702, 37, ''),
                                 (739, 37, ''), (776, 37, '')):
        desc[offset:offset + length] = text.encode('ascii')[:length].ljust(length, b' ')
    desc[813:830] = dt17
    desc[830:847] = dt17
    desc[847:864] = b'0' * 16 + b'\x00'
    desc[864:881] = b'0' * 16 + b'\x00'
    desc[881] = 1
    return bytes(desc)


def build_iso(source: str, output: str, label: str | None = None) -> str:
    """Write an ISO 9660 + Joliet image of source to output. Return output."""
    now = time.gmtime()
    dt7 = _datetime7(now)
    dt17 = _datetime17(now)
    output = os.path.abspath(output)
    label = sanitize_label(label if label is not None else os.path.basename(os.path.abspath(source)))

    root = _build_tree(source)
    _assign_names(root)
    dirs = _bfs(root)
    for index, node in enumerate(dirs, start=1):
        node.pt_index = index

    for kind in ('pvd', 'joliet'):
        for node in dirs:
            _offsets, total = _pack_directory(node, kind)
            if kind == 'pvd':
                node.iso_size = total
            else:
                node.joliet_size = total

    pvd_pt_size = _path_table_size(dirs, 'pvd')
    joliet_pt_size = _path_table_size(dirs, 'joliet')
    next_lba = 19  # 16 system sectors + PVD + SVD + terminator

    def allocate(sectors: int) -> int:
        nonlocal next_lba
        start = next_lba
        next_lba += sectors
        return start

    def table_sectors(size: int) -> int:
        return max(1, (size + SECTOR - 1) // SECTOR)

    pvd_l_lba = allocate(table_sectors(pvd_pt_size))
    pvd_m_lba = allocate(table_sectors(pvd_pt_size))
    joliet_l_lba = allocate(table_sectors(joliet_pt_size))
    joliet_m_lba = allocate(table_sectors(joliet_pt_size))

    for node in dirs:
        node.iso_extent = allocate(node.iso_size // SECTOR)
    for node in dirs:
        node.joliet_extent = allocate(node.joliet_size // SECTOR)

    files: list[IsoFile] = []
    for node in dirs:
        for item in node.files:
            item.extent = next_lba
            next_lba += (item.size + SECTOR - 1) // SECTOR
            files.append(item)

    total_sectors = next_lba
    if total_sectors > 0xFFFFFFFF:
        raise IsoError('The image is too large for ISO 9660.')

    pvd_pt = _path_table(dirs, 'pvd', big_endian=False)
    pvd_pt_m = _path_table(dirs, 'pvd', big_endian=True)
    joliet_pt = _path_table(dirs, 'joliet', big_endian=False)
    joliet_pt_m = _path_table(dirs, 'joliet', big_endian=True)
    assert len(pvd_pt) == pvd_pt_size and len(joliet_pt) == joliet_pt_size

    pvd = _volume_descriptor('pvd', root, label, total_sectors, pvd_pt_size,
                             pvd_l_lba, pvd_m_lba, dt7, dt17)
    svd = _volume_descriptor('joliet', root, label, total_sectors, joliet_pt_size,
                             joliet_l_lba, joliet_m_lba, dt7, dt17)
    terminator = bytes([255]) + b'CD001' + bytes([1]) + bytes(SECTOR - 7)

    temporary = output + '.tmp-' + str(os.getpid())
    try:
        with open(temporary, 'wb') as handle:
            handle.write(bytes(16 * SECTOR))
            handle.write(pvd)
            handle.write(svd)
            handle.write(terminator)
            for table in (pvd_pt, pvd_pt_m, joliet_pt, joliet_pt_m):
                handle.write(table)
                padding = (-len(table)) % SECTOR
                if padding:
                    handle.write(bytes(padding))
            for node in dirs:
                handle.write(_render_directory(node, 'pvd', dt7))
            for node in dirs:
                handle.write(_render_directory(node, 'joliet', dt7))
            for item in files:
                if item.size == 0:
                    continue
                if handle.tell() != item.extent * SECTOR:
                    raise IsoError('Internal ISO layout error at %s.' % item.name)
                remaining = item.size
                with open(item.path, 'rb') as source_handle:
                    while remaining > 0:
                        chunk = source_handle.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise IsoError('%s changed size while the ISO was written.' % item.path)
                        handle.write(chunk)
                        remaining -= len(chunk)
                padding = (-item.size) % SECTOR
                if padding:
                    handle.write(bytes(padding))
            if handle.tell() != total_sectors * SECTOR:
                raise IsoError('Internal ISO size mismatch.')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return output
