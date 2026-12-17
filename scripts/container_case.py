"""Bounded host subprocess/archive primitives; candidate artifacts are never imported."""
import io
import os
import subprocess
import tarfile
import tempfile
import time
from pathlib import PurePosixPath

MAX_PACKAGE = 4 * 1024 * 1024
MAX_CAPTURE = 8 * 1024 * 1024


def command(argv, timeout=30, limit=MAX_CAPTURE, stdin=None):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as inp:
        if stdin is not None:
            inp.write(stdin)
            inp.seek(0)
        process = subprocess.Popen(argv, stdin=inp if stdin is not None else subprocess.DEVNULL,
                                   stdout=out, stderr=err)
        start = time.monotonic()
        failure = None
        while process.poll() is None:
            if out.tell() + err.tell() > limit:
                failure = 'capture size exceeded'
                process.kill()
                break
            if time.monotonic() - start > timeout:
                failure = 'command timeout'
                process.kill()
                break
            time.sleep(.02)
        process.wait()
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(limit + 1), err.read(limit + 1)
        if len(stdout) + len(stderr) > limit:
            failure = 'capture size exceeded'
        if failure:
            raise RuntimeError(failure)
        return process.returncode, stdout, stderr


def relative(name):
    if not isinstance(name, str) or not name or '\\' in name or ':' in name:
        raise ValueError('unsafe package path')
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ('', '.', '..') for part in name.split('/')):
        raise ValueError('unsafe package path')
    return name


def package_files(root):
    root = root.absolute()
    if root.is_symlink() or getattr(root, 'is_junction', lambda: False)() or not root.is_dir():
        raise ValueError('package must be a regular directory')
    result = {}
    for path in root.rglob('*'):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise ValueError('package links forbidden')
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError('package special files forbidden')
        name = relative(path.relative_to(root).as_posix())
        if path.stat().st_size > 1024 * 1024:
            raise ValueError('package file exceeds 1 MiB')
        result[name] = path.read_bytes()
        if len(result) > 256 or sum(map(len, result.values())) > MAX_PACKAGE:
            raise ValueError('package exceeds transfer bounds')
    if not result:
        raise ValueError('package contains no regular files')
    return result


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w') as tar:
        directories = set()
        for name, value in files.items():
            relative(name)
            if not isinstance(value, bytes):
                raise ValueError('transfer data must be bytes')
            parent = PurePosixPath(name).parent
            while str(parent) != '.':
                directories.add(str(parent))
                parent = parent.parent
        for name in sorted(directories, key=lambda p: (p.count('/'), p)):
            entry = tarfile.TarInfo(name)
            entry.type, entry.mode, entry.uid, entry.gid = tarfile.DIRTYPE, 0o755, 1000, 1000
            tar.addfile(entry)
        for name, value in files.items():
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode, entry.uid, entry.gid = len(value), 0o644, 1000, 1000
            tar.addfile(entry, io.BytesIO(value))
    return stream.getvalue()


def unpack(raw, prefix, limit=MAX_CAPTURE):
    result = {}
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as tar:
        total = 0
        for item in tar:
            name = relative(item.name.rstrip('/'))
            if name in seen:
                raise ValueError('duplicate candidate artifact')
            seen.add(name)
            if item.isdir():
                continue
            if not item.isreg() or item.size > limit:
                raise ValueError('unsafe candidate artifact')
            if name != prefix and not name.startswith(prefix + '/'):
                raise ValueError('unexpected candidate artifact path')
            total += item.size
            if total > limit:
                raise ValueError('candidate artifacts exceed limit')
            result[name[len(prefix):].lstrip('/')] = tar.extractfile(item).read(limit + 1)
    return result
