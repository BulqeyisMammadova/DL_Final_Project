"""Signal a running HomeSound copy without publishing its dashboard address."""
import ctypes
from ctypes import wintypes
import hashlib
import ntpath
import os
from pathlib import Path


def _name(directory, profile):
    scope = ntpath.normcase(str(directory)) + '\0' + ntpath.normcase(str(profile))
    return 'Local\\HomeSound.Open.' + hashlib.sha256(scope.encode('utf-16le')).hexdigest()


def _kernel():
    if os.name != 'nt':
        return None
    api = ctypes.WinDLL('kernel32.dll', use_last_error=True)
    api.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    api.CreateEventW.restype = wintypes.HANDLE
    api.SetEvent.argtypes = api.CloseHandle.argtypes = (wintypes.HANDLE,)
    api.SetEvent.restype = api.CloseHandle.restype = wintypes.BOOL
    api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    api.WaitForSingleObject.restype = wintypes.DWORD
    return api


class Instance:
    """One Windows dashboard per signed-in profile, including other extractions."""
    def __init__(self):
        self._api = _kernel()
        self._handle = None
        self.secondary = False

    def __enter__(self):
        if self._api is None:
            return self
        # New releases share the same user profile and UDP receiver.
        name = _name('HomeSoundWiFi', Path.home().resolve())
        # Creation and lookup are atomic. Default ACL, non-inheritable handle,
        # auto-reset, initially quiet. Rapid relaunches coalesce into one request.
        ctypes.set_last_error(0)
        handle = self._api.CreateEventW(None, False, False, name)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        self._handle = handle
        self.secondary = error == 183  # ERROR_ALREADY_EXISTS
        if self.secondary:
            try:
                if not self._api.SetEvent(handle):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                self._close()
        return self

    def requested(self):
        if self._handle is None:
            return False
        status = self._api.WaitForSingleObject(self._handle, 0)
        if status == 0:  # WAIT_OBJECT_0
            return True
        if status == 258:  # WAIT_TIMEOUT
            return False
        raise ctypes.WinError(ctypes.get_last_error())

    def _close(self):
        if self._handle is not None:
            handle, self._handle = self._handle, None
            self._api.CloseHandle(handle)

    def __exit__(self, *exc):
        self._close()
