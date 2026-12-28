"""Cross-process exclusion between layout publication and the operator app.

Advisory ``flock`` files in the data directory. The kernel drops them when a
process dies, so a crash never leaves a stale block behind. POSIX only: on
other platforms every acquisition raises ``OSError``.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows development machines
    fcntl = None

SESSION_LOCK = ".session.lock"          # shared while an operator session is active
APP_LOCK = ".operator-app.lock"         # shared while the operator app runs
SERVER_LOCK = ".layout-editor.lock"     # exclusive: one server owns the master

_app_handle: int | None = None


def data_file(name: str) -> Path:
    from runtime.path_resolver import RuntimePathResolver
    return RuntimePathResolver().data_dir / name


def try_lock(path: Path, *, shared: bool = False) -> int | None:
    """Return a lock handle, or None when another holder conflicts."""
    if fcntl is None:
        raise OSError("File locking is not available on this platform")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        from core.atomic_write import group_shared_mode
        mode = group_shared_mode(path.parent)
        if mode is not None:
            try:
                os.fchmod(fd, mode)
            except OSError:
                pass  # Created by the other group member; its mode already applies.
        fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    except BaseException:
        os.close(fd)
        raise
    return fd


def wait_shared(path: Path, timeout: float = 2.0) -> int | None:
    """Shared lock, waiting out a publication in progress (milliseconds)."""
    deadline = time.monotonic() + timeout
    while True:
        fd = try_lock(path, shared=True)
        if fd is not None or time.monotonic() >= deadline:
            return fd
        time.sleep(0.02)


def release(fd: int | None) -> None:
    if fd is not None:
        os.close(fd)


def hold_operator_app() -> None:
    """Called once by the GUI process, before it reads layout or seat names."""
    global _app_handle
    if _app_handle is None:
        _app_handle = wait_shared(data_file(APP_LOCK))
