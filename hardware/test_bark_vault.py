"""Offline vault checks. No real credentials or network operations."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import bark_vault as vault


_KEY = 'demo' * 5 + '42'
_SEALED = b'\0opaque\0payload\xff'


class VaultTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.path = Path(home.name) / 'local' / 'bark.key'

    def windows(self):
        self.crypt = Mock()
        self.kernel = Mock()
        self.crypt.CryptProtectData.side_effect = self.transform
        self.crypt.CryptUnprotectData.side_effect = self.transform
        self.kernel.LocalFree.side_effect = self.free
        self.plain = _KEY.encode()
        self.freed = []
        with patch.object(sys, 'platform', 'win32'), patch.object(
                ctypes, 'WinDLL', create=True, side_effect=[self.crypt, self.kernel]):
            return vault.Vault(self.path)

    def transform(self, source, description, entropy, reserved, prompt, flags, output):
        self.assertEqual((description, reserved, prompt, flags), (None, None, None, 1))
        self.assertIsNotNone(entropy)
        blob_pointer = ctypes.POINTER(vault._Blob)
        src = ctypes.cast(source, blob_pointer).contents
        dst = ctypes.cast(output, blob_pointer).contents
        data = ctypes.string_at(src.pbData, src.cbData)
        if data == _KEY.encode():
            result = _SEALED
        elif data == _SEALED:
            result = self.plain
        else:
            return 0
        self.buffer = (ctypes.c_ubyte * len(result)).from_buffer_copy(result)
        dst.cbData = len(result)
        dst.pbData = self.buffer
        return 1

    def free(self, address):
        self.assertEqual(ctypes.cast(address, ctypes.c_void_p).value,
                         ctypes.addressof(self.buffer))
        self.freed.append(bytes(self.buffer))
        return None

    def test_save_load_delete(self):
        store = self.windows()
        self.assertTrue(store.available)
        self.assertFalse(store.saved)
        self.assertFalse(self.path.parent.exists())
        with self.assertRaises(vault.VaultError):
            store.load()
        store.save(_KEY)
        self.assertTrue(store.saved)
        self.assertEqual(self.path.read_bytes(), _SEALED)
        self.assertEqual(store.load(), _KEY)
        self.assertEqual(self.freed, [_SEALED, bytes(len(_KEY))])
        self.assertEqual(self.crypt.CryptProtectData.argtypes[1], wintypes.LPCWSTR)
        self.assertEqual(self.crypt.CryptUnprotectData.argtypes[1], ctypes.POINTER(wintypes.LPWSTR))
        self.assertEqual(self.kernel.LocalFree.argtypes, (wintypes.HLOCAL,))
        self.assertEqual(self.kernel.LocalFree.restype, wintypes.HLOCAL)
        store.forget()
        store.forget()
        self.assertFalse(store.saved)
        self.assertFalse(list(self.path.parent.iterdir()))

    def test_no_fallback_outside_windows_or_with_missing_dll(self):
        for platform in ('linux', 'win32'):
            with self.subTest(platform=platform), patch.object(sys, 'platform', platform), \
                    patch.object(ctypes, 'WinDLL', create=True, side_effect=OSError()) as dll:
                store = vault.Vault(self.path)
                self.assertFalse(store.available)
                with self.assertRaises(vault.VaultError):
                    store.save(_KEY)
                self.assertFalse(self.path.parent.exists())
                self.path.parent.mkdir()
                self.path.write_bytes(_SEALED)
                with self.assertRaises(vault.VaultError):
                    store.load()
                store.forget()
                self.path.parent.rmdir()
                self.assertEqual(dll.call_count, int(platform == 'win32'))

    def test_corrupt_wrong_account_or_oversize(self):
        store = self.windows()
        self.path.parent.mkdir()
        for data in (b'', _KEY.encode() + b'!', bytes(65537)):
            self.path.write_bytes(data)
            with self.assertRaises(vault.VaultError):
                store.load()
        self.assertEqual(self.crypt.CryptUnprotectData.call_count, 1)
        self.path.write_bytes(_SEALED)
        self.plain = b'\xff'
        with self.assertRaises(vault.VaultError) as caught:
            store.load()
        self.assertIsNone(caught.exception.__context__)
        self.assertEqual(self.freed, [b'\x00'])

    def test_failure_preserves_old_file_and_suppresses_diagnostics(self):
        store = self.windows()
        for invalid in (None, b'key', '', 'x' * 4097, '\ud800'):
            with self.assertRaises(vault.VaultError):
                store.save(invalid)
        self.crypt.CryptProtectData.assert_not_called()
        self.assertFalse(self.path.parent.exists())
        self.path.parent.mkdir()
        self.path.write_bytes(b'previous')
        for failure in (patch('air.os.replace', side_effect=PermissionError(_KEY)),
                        patch.object(self.crypt.CryptProtectData, 'side_effect', lambda *args: 0)):
            with failure, self.assertRaises(vault.VaultError) as caught:
                store.save(_KEY)
            self.assertNotIn(_KEY, str(caught.exception))
            self.assertIsNone(caught.exception.__context__)
            self.assertEqual(self.path.read_bytes(), b'previous')
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    @unittest.skipUnless(sys.platform == 'win32', 'Requires Windows DPAPI')
    def test_windows_round_trip_across_instances(self):
        vault.Vault(self.path).save(_KEY)
        self.assertNotIn(_KEY.encode(), self.path.read_bytes())
        self.assertEqual(vault.Vault(self.path).load(), _KEY)


if __name__ == '__main__':
    unittest.main()
