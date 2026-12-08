"""An exclusive, per-incident lock across processes, held while an action is checked and applied.

Two `approve` commands on the same pause can run at once. Without a lock both read the audit
log and the ledger, both find no apply, and both apply. The executor holds this lock from the
moment it looks for a recorded apply until the apply record is written, so the second process
waits and then finds the first one's record.

The lock is an OS file lock on `<audit dir>/<incident id>.lock`. The OS drops it when the
process dies, so a crash never leaves a stale lock behind.
"""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

WINDOWS_RETRY_SECONDS = 0.05


@contextmanager
def incident_lock(path: Path) -> Iterator[None]:
    """Hold an exclusive lock on `path` (created if missing) until the block ends."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as handle:
        if os.name == "nt":  # pragma: no cover - exercised on Windows only
            import msvcrt

            handle.seek(0)
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(WINDOWS_RETRY_SECONDS)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
