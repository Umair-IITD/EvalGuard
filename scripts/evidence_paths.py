"""Canonical receipt identities; native input paths and serialized keys are distinct."""
import hashlib
import os
from pathlib import Path


def evidence_key(path, root):
    raw = os.fspath(path)
    if not raw or any(ord(c) < 32 for c in raw):
        raise ValueError('invalid native evidence path')
    if '..' in raw.replace('\\', '/').split('/'):
        raise ValueError('evidence traversal forbidden')
    root = Path(root).resolve(strict=True)
    p = Path(path)
    p = p if p.is_absolute() else root/p
    resolved = p.resolve(strict=True)
    if root not in resolved.parents or not resolved.is_file():
        raise ValueError('evidence must be a file inside trusted root')
    # For new evidence reject aliases, including parent links and junctions.
    for current in (p, *p.parents):
        if current.is_symlink() or getattr(current, 'is_junction', lambda: False)():
            raise ValueError('linked evidence forbidden')
        if current == root:
            break
    return resolved.relative_to(root).as_posix()


def serialized_path(key, root):
    if (not isinstance(key, str) or not key or key.startswith('/')
            or '\\' in key or ':' in key or any(ord(c) < 32 for c in key)
            or any(part in ('', '.', '..') for part in key.split('/'))):
        raise ValueError('noncanonical serialized evidence key')
    if evidence_key(Path(root)/key, root) != key:
        raise ValueError('serialized evidence identity mismatch')
    return Path(root).resolve()/key


def evidence_links(paths, root):
    result = {}
    for path in paths:
        key = evidence_key(path, root)
        if key in result:
            raise ValueError('duplicate canonical evidence identity')
        result[key] = hashlib.sha256(serialized_path(key, root).read_bytes()).hexdigest()
    return result
