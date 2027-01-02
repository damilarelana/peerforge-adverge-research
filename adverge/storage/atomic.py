"""Atomic file primitives (data write -> fsync -> rename -> dir fsync)."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any, Mapping


def fsync_dir(directory: Path) -> None:
    try:
        fd = os.open(str(directory), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


_fsync_dir = fsync_dir


def atomic_write_bytes(path: Path | str, data: bytes, *, mode: int | None = None) -> int:
    """Write bytes to a temporary sibling, fsync, then atomically replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(".%s.tmp.%d.%s" % (target.name, os.getpid(),
                                                secrets.token_hex(4)))
    try:
        with open(temp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(temp, mode)
        os.replace(temp, target)
        _fsync_dir(target.parent)
        return len(data)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def atomic_write_text(path: Path | str, text: str, *, encoding: str = "utf-8") -> int:
    return atomic_write_bytes(path, str(text).encode(encoding))


def atomic_write_json(path: Path | str, payload: Any, *,
                      sort_keys: bool = True, indent: int = 2) -> int:
    text = json.dumps(payload, indent=indent, sort_keys=sort_keys) + "\n"
    return atomic_write_text(path, text)
