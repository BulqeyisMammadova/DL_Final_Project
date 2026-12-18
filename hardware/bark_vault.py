"""Store a Bark key only when the dashboard explicitly requests it.

The encrypted file belongs in the user's local HomeSound folder. It contains
neither a plaintext fallback nor permission to send notifications on startup.
"""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys

from air import _write_key


_MAX_KEY = 4096
_MAX_BLOB = 65536
_CRYPTPROTECT_UI_FORBIDDEN = 0x01  # User scope. Never set CRYPTPROTECT_LOCAL_MACHINE.
_SYSTEM32 = 0x800  # LOAD_LIBRARY_SEARCH_SYSTEM32


class VaultError(ValueError):
    """A storage failure with no key, path or native diagnostic attached."""


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]

    @classmethod
    def wrap(cls, data):
        return cls(len(data), (ctypes.c_ubyte * len(data)).from_buffer(data))


class _DPAPI:
    def __init__(self):
        api = ctypes.WinDLL('crypt32.dll', winmode=_SYSTEM32)
        kernel = ctypes.WinDLL('kernel32.dll', winmode=_SYSTEM32)
        self.protect = api.CryptProtectData
        self.unprotect = api.CryptUnprotectData
        self.free = kernel.LocalFree
        blob = ctypes.POINTER(_Blob)
        tail = (blob, wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, blob)
        self.protect.argtypes = (blob, wintypes.LPCWSTR, *tail)
        self.unprotect.argtypes = (blob, ctypes.POINTER(wintypes.LPWSTR), *tail)
        self.protect.restype = self.unprotect.restype = wintypes.BOOL
        self.free.argtypes = (wintypes.HLOCAL,)
        self.free.restype = wintypes.HLOCAL

    def transform(self, data, *, decrypt):
        source = _Blob.wrap(data)
        # Bind the ciphertext to this use. This public context is not a secret.
        entropy = _Blob.wrap(bytearray(b'HomeSound/Bark/v1'))
        result = _Blob()
        function = self.unprotect if decrypt else self.protect
        if not function(ctypes.byref(source), None, ctypes.byref(entropy), None,
                        None, _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result)):
            raise VaultError()
        try:
            size = result.cbData
            if not result.pbData or not 0 < size <= (_MAX_KEY if decrypt else _MAX_BLOB):
                raise VaultError()
            if decrypt:
                buffer = (ctypes.c_ubyte * size).from_address(ctypes.addressof(result.pbData.contents))
                return str(buffer, 'utf-8')
            return ctypes.string_at(result.pbData, size)
        finally:
            if result.pbData:
                if decrypt:
                    ctypes.memset(result.pbData, 0, result.cbData)
                self.free(result.pbData)


class Vault:
    """No key cache. Only save() creates a directory or writes a file."""

    def __init__(self, path: Path):
        self._path = Path(path)
        self._api = None
        if sys.platform == 'win32':
            try:
                self._api = _DPAPI()
            except (AttributeError, OSError):
                pass

    @property
    def available(self) -> bool:
        return self._api is not None

    @property
    def saved(self) -> bool:
        try:
            return self._path.is_file()
        except OSError:
            return False

    def save(self, key: str) -> None:
        if not self.available or type(key) is not str or not 0 < len(key) <= _MAX_KEY:
            raise VaultError()
        try:
            raw = bytearray(key, 'utf-8')
            try:
                if len(raw) > _MAX_KEY:
                    raise VaultError()
                encrypted = self._api.transform(raw, decrypt=False)
            finally:
                raw[:] = bytes(len(raw))
            _write_key(self._path, encrypted)
            return
        except Exception:
            # Discard even the chained exception before crossing the API boundary.
            pass
        raise VaultError()

    def load(self) -> str:
        if not self.available:
            raise VaultError()
        try:
            with self._path.open('rb') as file:
                encrypted = bytearray(file.read(_MAX_BLOB + 1))
            if 0 < len(encrypted) <= _MAX_BLOB:
                return self._api.transform(encrypted, decrypt=True)
        except Exception:
            pass
        raise VaultError()

    def forget(self) -> None:
        try:
            self._path.unlink(missing_ok=True)
            return
        except OSError:
            pass
        raise VaultError()
