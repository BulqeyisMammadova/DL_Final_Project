"""Standalone Wi-Fi pairing -> bridge restart -> MQTT and phone acknowledgements.

Only ephemeral loopback TCP ports are used. A class ID substitutes for inference.
"""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import bridge
import wifi


@contextmanager
def serving(server):
    with server:
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()


def request(server, path, payload=None, origin=None):
    conn = HTTPConnection(*server.server_address, timeout=2)
    try:
        if payload is None:
            conn.request('GET', path)
        else:
            conn.request('POST', path, json.dumps(payload),
                         {'Content-Type': 'application/json', 'Origin': origin})
        response = conn.getresponse()
        body = response.read()
        return response.status, json.loads(body) if body else None
    finally:
        conn.close()


class Handoff(unittest.TestCase):
    def test_pair_restart_and_ack(self):
        with TemporaryDirectory() as tmp, patch.object(wifi, 'HOME', Path(tmp)):
            (Path(tmp) / 'setup.html').write_bytes(b'<!doctype html>')
            keyfile = Path(tmp) / 'pair.key'
            key = secrets.token_bytes(32)
            setup, url = wifi.server(wifi.Air('10.0.0.2', keyfile))
            base = urlsplit(url)
            with serving(setup):
                pair = base.path + 'pair'
                payload = {'key': key.hex()}
                self.assertEqual(request(setup, pair, payload, 'null')[0], 403)
                self.assertFalse(keyfile.exists())
                self.assertEqual(request(setup, pair, payload, 'http://' + base.netloc),
                                 (200, {'ok': True}))
                self.assertEqual(request(setup, base.path + 'wifi'),
                                 (200, {'paired': True, 'board': ''}))
            self.assertEqual(keyfile.read_bytes(), key)

            link = bridge.Link()
            link.air = bridge.Air('10.0.0.2', keyfile)
            link.bus.start()
            self.addCleanup(link.bus.close)
            self.assertTrue(link.pc({'live': False})['air']['paired'])
            phone = bridge.LocalHTTP(('127.0.0.1', 0), bridge.handler(link, '/phone/', {}))
            with serving(phone):
                ping = link.ping()['seq']
                check = self.next_event(phone, 0)
                self.assertEqual((check['type'], check['seq']), ('connection_check', ping))
                request(phone, f'/phone/events?after={ping}&checked={ping}&seen={ping}')
                status = link.pc({'live': True, 'label': 2, 'score': 0.91})
                self.assertEqual((status['checked'], status['seen']), (ping, 0))
                event = self.next_event(phone, ping)
                self.assertEqual(event['label'], 'doorbell')
                seq = event['seq']
                self.assertEqual(request(phone, f'/phone/events?after={seq}&seen={seq}')[0], 200)
                self.assertEqual(link.pc({'live': True})['seen'], seq)

    def next_event(self, phone, cursor):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            status, data = request(phone, f'/phone/events?after={cursor}')
            self.assertEqual(status, 200)
            if data['events']:
                self.assertEqual(len(data['events']), 1)
                return data['events'][0]
            time.sleep(0.01)
        self.fail('No event returned by MQTT before deadline')


if __name__ == '__main__':
    unittest.main()
