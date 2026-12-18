"""Loopback startup checks. No real Windows settings, desktop or board are used."""
from contextlib import ExitStack
from http.client import HTTPConnection
import ipaddress
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch
from urllib.parse import urlsplit

import air
import bridge

HOST = '127.0.0.1'


class LoopbackSocket(socket.socket):
    def bind(self, address):
        if address[0] != '0.0.0.0' or self.type != socket.SOCK_DGRAM:
            raise AssertionError('Unexpected receiver bind')
        return super().bind((HOST, address[1]))


class TestStartup(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        use = self.stack.enter_context
        profile = use(tempfile.TemporaryDirectory())
        use(patch.dict(os.environ, HOME=profile, USERPROFILE=profile, LOCALAPPDATA=profile))
        # Use tiny fixtures so the tests never need or read production model assets.
        root = Path(profile)
        (root / 'pc').mkdir()
        (root / 'flow').mkdir()
        for name, data in [('pc/app.html', b'__LANADDR__'), ('flow/index.html', b'phone'),
                           ('pc/setup.html', b''), ('ONIZLEME.html', b'')]:
            (root / name).write_bytes(data)
        use(patch.object(bridge, 'HOME', root))
        use(patch.object(bridge, 'Bus'))
        self.access = use(patch.object(bridge.win_access, 'check', return_value=('mock', True)))
        for module in (bridge, air):
            use(patch.object(module, 'PRIVATE', [ipaddress.ip_network('127.0.0.0/8')]))
        # Redirect only the receiver's wildcard socket, leaving HTTP on real loopback.
        udp = SimpleNamespace(**dict(vars(socket), socket=LoopbackSocket))
        use(patch.object(air, 'socket', udp))
        use(patch.object(air, 'PORT', 0))
        # Reserve two OS-assigned ports for the fallback and firewall mocks.
        # Keep both sockets until their distinct numbers are known.
        with socket.socket() as a, socket.socket() as b:
            a.bind((HOST, 0))
            b.bind((HOST, 0))
            ports = (a.getsockname()[1], b.getsockname()[1])
        use(patch.object(bridge.win_access, 'PHONE_PORTS', ports))

    def occupy(self, kind, port=0):
        sock = self.stack.enter_context(socket.socket(socket.AF_INET, kind))
        if os.name == 'nt':
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((HOST, port))
        if kind == socket.SOCK_STREAM:
            sock.listen(1)
        return sock

    def start(self):
        link, lan, desk, pc, phone = bridge.start(HOST, configure=True)
        self.stack.callback(link.bus.close)
        self.stack.callback(link.watch.close)
        self.stack.callback(link.air.close)
        for server in (desk, lan):
            self.stack.callback(server.server_close)
            self.stack.callback(server.shutdown)
        return link, lan.server_port, pc, phone

    def fetch(self, url):
        parsed = urlsplit(url)
        self.assertEqual(parsed.hostname, HOST)
        client = HTTPConnection(HOST, parsed.port, timeout=3)
        try:
            client.request('GET', parsed.path)
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            return response.read()
        finally:
            client.close()

    def test_phone_port_in_use_selects_bound_port_for_qr_and_access(self):
        busy = bridge.win_access.PHONE_PORTS[0]
        first = self.occupy(socket.SOCK_STREAM, busy)
        link, port, pc, phone = self.start()
        self.assertNotEqual(port, busy)
        self.assertEqual(urlsplit(phone).port, port)
        self.assertTrue(urlsplit(phone).path.startswith('/p/'))
        self.assertEqual(self.fetch(pc+'watch.svg'), bridge.qrsvg(bridge.BARK_STORE))
        self.assertEqual(self.fetch(pc), f'{HOST}:{port}'.encode())
        self.assertEqual(self.fetch(pc + 'pair.svg'), bridge.qrsvg(phone))
        self.assertEqual(self.fetch(phone), b'phone')
        self.assertEqual(link.air_error, '')
        self.access.assert_called_once_with(HOST, port, True)
        self.assertEqual(first.getsockname(), (HOST, busy))

    def test_no_access_change_for_dynamic_phone_port(self):
        busy = self.occupy(socket.SOCK_STREAM).getsockname()[1]
        with patch.object(bridge.win_access, 'PHONE_PORTS', (busy,)):
            link, port, _, phone = self.start()
        self.assertNotEqual(busy, port)
        self.assertFalse(link.net_ok)
        self.assertEqual(self.fetch(phone), b'phone')
        self.access.assert_not_called()

    def test_reservation_is_reused_until_closed(self):
        receiver = air.Air(HOST)
        self.stack.callback(receiver.close)
        sock = receiver.reserve()
        self.assertIs(receiver.reserve(), sock)
        self.assertIsNone(receiver._thread)
        self.assertIs(receiver.start(), receiver)
        self.assertIs(receiver._socket, sock)
        thread = receiver._thread
        receiver.start()
        self.assertIs(receiver._thread, thread)
        receiver.close()
        self.assertFalse(thread.is_alive())
        self.assertEqual(sock.fileno(), -1)
        self.access.assert_not_called()

    def test_udp_access_only_after_release_and_no_repeated_checks(self):
        blocker = self.occupy(socket.SOCK_DGRAM)
        air.PORT = blocker.getsockname()[1]  # Restored by the patch in setUp.
        link, port, _, _ = self.start()
        self.assertEqual(link.air_error, bridge.PORT_BUSY)
        bridge.retry_receiver(link, HOST, port)
        self.access.assert_called_once_with(HOST, port, False)
        self.assertIsNone(link.air._socket)
        blocker.close()
        bridge.retry_receiver(link, HOST, port)
        self.assertEqual(link.air_error, '')
        self.assertEqual(link.air._socket.getsockname(), (HOST, air.PORT))
        self.assertTrue(link.air._thread.is_alive())
        bridge.retry_receiver(link, HOST, port)
        self.assertEqual(self.access.call_args_list, [call(HOST, port, False), call(HOST, port, True)])

    def test_declined_check_does_not_reprompt_when_udp_recovers(self):
        self.access.return_value = ('declined', False)
        blocker = self.occupy(socket.SOCK_DGRAM)
        air.PORT = blocker.getsockname()[1]
        link, port, _, _ = self.start()
        blocker.close()
        bridge.retry_receiver(link, HOST, port)
        self.assertEqual(link.air_error, '')
        self.assertFalse(link.net_ok)
        self.access.assert_called_once_with(HOST, port, False)

    def test_secondary_launch_never_starts_or_removes_access(self):
        with patch.object(bridge, 'Instance') as guard, patch.object(bridge, 'launch') as launch:
            guard.return_value.__enter__.return_value.secondary = True
            with patch.object(sys, 'argv', ['bridge.py']):
                bridge.main()
            with patch.object(sys, 'argv', ['bridge.py', '--remove-access']):
                with self.assertRaises(RuntimeError):
                    bridge.main()
            launch.assert_not_called()
        self.access.assert_not_called()


if __name__ == '__main__':
    unittest.main()
