"""Lock adapter: flock(LOCK_EX|LOCK_NB) on <root>/lock. The file content is diagnostic only."""

import json
import os

from sb_installer.domain.errors import InstallerError


class _Held:
    def __init__(self, fd):
        self._fd = fd

    def release(self):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None


class FlockLock:
    def acquire(self, path, diagnostic):
        import fcntl
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise InstallerError("lock_busy", "another installer holds the lock; try again when it has finished") from None
        except Exception:
            os.close(fd)
            raise
        self._write_diagnostic(fd, diagnostic)
        return _Held(fd)

    def is_held(self, path):
        """Read-only probe: True when another process holds the lock. Never creates, truncates or writes the lock file."""
        import fcntl
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        except OSError:
            return False
        finally:
            os.close(fd)
        return False

    def _write_diagnostic(self, fd, diagnostic):
        os.ftruncate(fd, 0)
        os.pwrite(fd, json.dumps(diagnostic, sort_keys=True).encode("utf-8"), 0)
