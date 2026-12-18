"""Deterministic beacon diagnostics with no network or user settings."""
import hmac
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import air


class BeaconDiagnosis(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.receiver = air.Air('192.168.4.10', Path(temp.name) / 'pair.key')
        self.receiver.set_key(b'k' * 32)
        self.sock = Mock()
        self.addCleanup(self.sock.sendto.assert_not_called)

    def beacon(self, now, key=b'k', route='192.168.4.10'):
        head = b'HSB1' + bytes([now]) * 16
        packet = head + hmac.digest(key * 32, head, 'sha256')
        with patch.object(air.socket, 'socket') as factory:
            factory.return_value.__enter__.return_value.getsockname.return_value = (route, 0)
            self.receiver._beacon(self.sock, packet, ('192.168.4.12', 4211), now)
            if key != b'k':
                factory.assert_not_called()

    def check(self, now, code, board=''):
        with patch.object(air.time, 'monotonic', return_value=now):
            status = self.receiver.status()
        self.assertEqual(status['diagnosis'], code)
        self.assertEqual(status['board'], board)

    def test_bad_hmac_expires_and_clears_on_key_change(self):
        self.check(0, '')
        self.beacon(1, key=b'x')
        self.check(5.99, 'unverified')
        self.check(6, '')
        self.beacon(7, key=b'x')
        self.receiver.set_key(b'z' * 32)
        self.check(8, '')

    def test_verified_route_precedes_noise(self):
        self.beacon(2, route='192.168.7.50')
        self.beacon(3, key=b'x')
        self.check(6, 'route')
        self.check(7, 'unverified')
        self.check(8, '')

    def test_valid_board_suppresses_errors(self):
        self.beacon(1, route='192.168.7.50')
        self.beacon(2)
        self.beacon(3, key=b'x')
        self.check(4, '', '192.168.4.12')
        self.receiver.forget()
        self.check(5, '')
