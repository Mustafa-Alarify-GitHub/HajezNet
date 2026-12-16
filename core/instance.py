import win32api
import win32event
import winerror


def acquire_instance():
    handle = win32event.CreateMutex(None, False, "HajezNet_SingleInstance_Mutex_2026")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        handle.Close()
        return None
    return handle
