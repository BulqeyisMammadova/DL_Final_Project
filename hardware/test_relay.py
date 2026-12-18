"""Offline HTTPS relay tests. Every connection uses an in-memory mock."""
import socket
import ssl
import threading
import time
import unittest
from unittest.mock import patch

from watchpush import WatchPush

KEY = 'OfflineTestDevice'
SECRET = 'private-error-' + KEY
LIVE = dict(label_id=2, label='doorbell')


class RelayTests(unittest.TestCase):
    def setUp(self):
        transport = patch('watchpush.http.client.HTTPSConnection')
        self.https = transport.start()
        self.addCleanup(transport.stop)
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = b'{"code":200}'
        self.push = WatchPush()
        self.addCleanup(self.push.close)

    def wait(self, predicate):
        deadline = time.monotonic() + 3
        while not predicate():
            if time.monotonic() > deadline:
                self.fail('Relay worker did not finish')
            time.sleep(.005)

    def outcome(self, status, issue=None, submitted=False):
        self.wait(lambda: self.push.status()['status'] == status)
        state = self.push.status()
        self.assertNotIn(KEY, repr((state, self.push.layout())))
        if issue:
            self.assertEqual(state['issue'], issue)
            self.assertIs(state['submitted'], submitted)

    def test_local_failure_before_upload_allows_one_fallback(self):
        self.push = WatchPush('mock')
        self.addCleanup(self.push.close)
        self.push.enable(KEY)
        with patch('watchpush.bark_net.exchange', return_value=(0, b'', False, 'BK-LOCAL')) as exchange:
            self.assertTrue(self.push.send(LIVE))
            self.outcome('accepted')
            exchange.assert_called_once()
        self.conn.request.assert_called_once()
        self.assertEqual(self.conn.request.call_args.args, ('POST', '/push'))

    def test_local_failure_after_possible_upload_never_replays(self):
        self.push = WatchPush('mock')
        self.addCleanup(self.push.close)
        self.push.enable(KEY)
        with patch('watchpush.bark_net.exchange', return_value=(0, b'', True, 'BK-LOCAL')) as exchange:
            self.assertTrue(self.push.send(LIVE))
            self.outcome('failed', 'BK-LOCAL', True)
            exchange.assert_called_once()
        self.https.assert_not_called()

    def test_live_dns_failure_has_no_retry(self):
        self.conn.connect.side_effect = socket.gaierror(SECRET)
        self.push.enable(KEY)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'BK-DNS')
        self.conn.connect.assert_called_once()
        self.conn.request.assert_not_called()

    def test_tls_error_is_redacted_and_never_retried(self):
        self.conn.connect.side_effect = ssl.SSLError(SECRET)
        self.push.enable(KEY)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'BK-TLS')
        self.conn.connect.assert_called_once()
        self.conn.request.assert_not_called()

    def test_bad_certificate_does_not_disable_tls_verification(self):
        self.conn.connect.side_effect = ssl.SSLCertVerificationError(SECRET)
        self.push.enable(KEY)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'BK-CERT')
        self.https.assert_called_once()
        ctx = self.https.call_args.kwargs['context']
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.conn.request.assert_not_called()

    def test_timeout_during_upload_is_not_retried(self):
        self.conn.request.side_effect = TimeoutError(SECRET)
        self.push.enable(KEY)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'BK-TIME', True)
        self.https.assert_called_once()
        self.conn.request.assert_called_once()

    def test_timeout_waiting_for_response_is_not_retried(self):
        self.conn.getresponse.side_effect = TimeoutError(SECRET)
        self.push.enable(KEY)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'BK-TIME', True)
        self.https.assert_called_once()
        self.conn.request.assert_called_once()

    def test_no_redirect_and_no_http_error_details(self):
        self.push.enable(KEY)
        for kind, code in enumerate((302, 307, 403, 503), 1):
            with self.subTest(code=code):
                self.reply.status = code
                self.reply.read.return_value = SECRET.encode()
                self.reply.getheader.return_value = 'https://invalid.example/' + KEY
                event = dict(label_id=kind, label=('door_knock','doorbell','alarm','baby_cry')[kind-1])
                self.assertTrue(self.push.send(event))
                self.outcome('failed', 'BK-KEY' if code == 403 else 'BK-HTTP-' + str(code), True)
                self.assertEqual(self.https.call_count, kind)
                self.assertEqual(self.conn.request.call_count, kind)
                self.assertEqual(self.https.call_args.args, ('api.day.app',))
                self.assertEqual(self.conn.request.call_args.args, ('POST', '/push'))
        self.reply.read.assert_not_called()

    def test_http_429_pauses_all_notifications(self):
        self.push.enable(KEY)
        self.reply.status = 429
        self.assertTrue(self.push.send(LIVE))
        self.outcome('limited')
        self.assertGreater(self.push.layout()['serverWait'], 0)
        self.assertFalse(self.push.send(dict(label_id=3, label='alarm')))
        self.conn.request.assert_called_once()
        self.reply.read.assert_not_called()

    def test_no_opt_in_no_upload(self):
        self.assertFalse(self.push.send(LIVE))
        self.https.assert_not_called()

    def test_acknowledgement_requires_numeric_success_code(self):
        self.push.enable(KEY)
        for kind, (name, body) in enumerate([
                ('door_knock', b'{"code":true}'), ('doorbell', b'{"code":"200"}'),
                ('alarm', b'{"code":200.0}'), ('baby_cry', b'{"code":200}' + b' ' * 8192)], 1):
            self.reply.read.return_value = body
            self.assertTrue(self.push.send(dict(label_id=kind, label=name)))
            self.outcome('failed', 'BK-REPLY', True)
            self.assertEqual(self.push.layout()['lastSend']['stage'], 'uncertain')
            self.reply.read.assert_called_with(8193)
            self.assertEqual(self.conn.request.call_count, kind)

    def test_application_429_also_prevents_post(self):
        self.push.enable(KEY)
        self.reply.read.return_value = b'{"code":429}'
        self.assertTrue(self.push.send(LIVE))
        self.outcome('limited')
        self.assertGreater(self.push.layout()['serverWait'], 0)
        self.assertFalse(self.push.send(dict(label_id=3, label='alarm')))
        self.conn.request.assert_called_once()

    def test_disable_while_connecting_cancels_both_sounds(self):
        self.push.enable(KEY)
        connected = threading.Barrier(3, timeout=3)
        release = threading.Event()

        def pause():
            connected.wait()
            release.wait(3)

        self.conn.connect.side_effect = pause
        try:
            self.assertTrue(self.push.send(LIVE))
            self.assertTrue(self.push.send(dict(label_id=3, label='alarm')))
            connected.wait()
            self.push.disable()
        finally:
            release.set()
        self.wait(lambda: self.conn.close.call_count == 2)
        self.assertIsNone(self.push.layout()['lastSend'])
        self.assertEqual(self.push.status(), dict(status='off', enabled=False, label=0))
        self.conn.request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
