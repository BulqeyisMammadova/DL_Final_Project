"""No desktop, URLs or real named events are used."""
import unittest
from unittest.mock import Mock, patch

import instance


class InstanceTests(unittest.TestCase):
    def test_session_folder_and_profile_scope(self):
        name = instance._name(r'C:\Downloads\App', r'C:\Users\Test')
        self.assertRegex(name, r'^Local\\HomeSound\.Open\.[0-9a-f]{64}$')
        self.assertEqual(name, instance._name('c:/downloads/app', 'c:/users/test'))
        self.assertNotEqual(name, instance._name('c:/downloads/old', 'c:/users/test'))
        self.assertNotEqual(name, instance._name('c:/downloads/app', 'c:/users/other'))

    def test_no_windows_api(self):
        with patch.object(instance, '_kernel', return_value=None), instance.Instance() as app:
            self.assertFalse(app.secondary)
            self.assertFalse(app.requested())

    def test_second_click_signals_existing_dashboard(self):
        api = Mock()
        api.CreateEventW.side_effect = [101, 102]
        api.WaitForSingleObject.side_effect = [258, 0, 258]
        with patch.object(instance, '_kernel', return_value=api), patch.object(instance, 'ctypes') as ffi:
            ffi.get_last_error.side_effect = [0, 183]
            with instance.Instance() as first:
                self.assertFalse(first.secondary)
                self.assertFalse(first.requested())
                with instance.Instance() as second:
                    self.assertTrue(second.secondary)
                    self.assertFalse(second.requested())
                    api.SetEvent.assert_called_once_with(102)
                    api.CloseHandle.assert_called_once_with(102)
                self.assertTrue(first.requested())
                self.assertFalse(first.requested())
                api.WaitForSingleObject.assert_called_with(101, 0)
            api.CloseHandle.assert_called_with(101)
            self.assertEqual(api.CloseHandle.call_count, 2)
            left, right = api.CreateEventW.call_args_list
            self.assertEqual(left, right)
            self.assertEqual(left.args[:3], (None, False, False))
            self.assertFalse(first.requested())

    def test_failed_signal_and_interrupted_start_release_handles(self):
        api = Mock()
        api.CreateEventW.side_effect = [101, 102, None]
        api.SetEvent.return_value = False
        with patch.object(instance, '_kernel', return_value=api), patch.object(instance, 'ctypes') as ffi:
            ffi.get_last_error.side_effect = [0, 183, 5, 5]
            ffi.WinError.return_value = OSError('access denied')
            with self.assertRaises(KeyboardInterrupt), instance.Instance():
                raise KeyboardInterrupt
            api.CloseHandle.assert_called_once_with(101)
            for _ in range(2):
                with self.assertRaises(OSError), instance.Instance():
                    self.fail('An instance error must not start a second listener.')
            self.assertEqual(api.CloseHandle.call_count, 2)
            api.CloseHandle.assert_called_with(102)


if __name__ == '__main__':
    unittest.main()
