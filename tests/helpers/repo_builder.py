"""Declarative construction and snapshotting of synthetic repositories in ``tmp_path``."""

import hashlib
import os
import stat
from collections.abc import Mapping
from pathlib import Path

Tree = Mapping[str, "str | bytes | Tree"]


def build(root: Path, tree: Tree) -> Path:
    """Create ``tree`` below ``root``: ``str``/``bytes`` values are files, mappings are
    directories. ``str`` content is written as UTF-8 without newline translation."""
    root.mkdir(parents=True, exist_ok=True)
    for name, value in tree.items():
        path = root / name
        if isinstance(value, Mapping):
            build(path, value)
        elif isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_bytes(value.encode("utf-8"))
    return root


def nested(depth: int, leaf: Tree | None = None, name: str = "d") -> Tree:
    """Return a chain of ``depth`` directories named ``name`` ending with ``leaf``."""
    tree: Tree = dict(leaf or {})
    for _ in range(depth):
        tree = {name: tree}
    return tree


def snapshot(root: Path) -> dict[str, tuple]:
    """Record name, kind, size, modification time and content hash of every entry below
    ``root`` without following links. Used to prove that the tree did not change."""
    result: dict[str, tuple] = {}
    pending = [root]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as iterator:
            items = sorted(iterator, key=lambda item: item.name)
        for item in items:
            path = Path(item.path)
            status = os.lstat(path)
            key = path.relative_to(root).as_posix()
            is_link = item.is_symlink() or item.is_junction()
            if is_link:
                result[key] = ("link", os.readlink(path))
            elif stat.S_ISDIR(status.st_mode):
                result[key] = ("dir", status.st_mtime_ns)
                pending.append(path)
            else:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                result[key] = ("file", status.st_size, status.st_mtime_ns, digest)
    return result
