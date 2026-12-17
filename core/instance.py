"""
HajezNet - Cross-Platform Single-Instance Guard
Uses Windows named mutex on win32 and POSIX flock lockfile on Linux/macOS.
"""

import os
import sys
import tempfile


class _PosixInstanceGuard:
    def __init__(self, fd: int, path: str):
        self._fd = fd
        self._path = path

    def Close(self):
        if self._fd is not None:
            try:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None


def acquire_instance():
    if sys.platform == "win32":
        import win32api
        import win32event
        import winerror

        handle = win32event.CreateMutex(None, False, "HajezNet_SingleInstance_Mutex_2026")
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            handle.Close()
            return None
        return handle

    import fcntl

    lock_path = os.path.join(tempfile.gettempdir(), "hajeznet_single_instance.lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return _PosixInstanceGuard(fd, lock_path)
