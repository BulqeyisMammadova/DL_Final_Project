"""Offline HTTPS relay tests. Every connection uses an in-memory mock."""
import json
import socket
import ssl
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from watchpush import WatchPush

TOPIC = 'hs-' + '37' * 16
SECRET = 'private-error-' + TOPIC
LIVE = dict(label_id=2, label='doorbell')


class RelayTests(unittest.TestCase):
    def setUp(self):
        transport = patch('watchpush.http.client.HTTPSConnection')
        self.https = transport.start()
        self.addCleanup(transport.stop)
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(dict(topic=TOPIC, event='message')).encode()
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
        self.assertNotIn(TOPIC, repr((state, self.push.layout())))
        if issue:
            self.assertEqual(state['issue'], issue)
            self.assertIs(state['submitted'], submitted)

    def test_manual_retry_connects_again_before_only_post(self):
        first = MagicMock()
        first.connect.side_effect = socket.gaierror(SECRET)
        self.https.side_effect = [first, self.conn]
        self.push.enable(TOPIC)
        self.assertTrue(self.push.probe())
        self.outcome('accepted')
        self.assertEqual(self.https.call_count, 2)
        first.request.assert_not_called()
        first.close.assert_called_once()
        self.conn.request.assert_called_once()
        self.assertEqual(self.conn.request.call_args.args, ('POST', '/'))
        self.assertFalse(self.push.test())

    def test_manual_dns_retry_stops_after_second_failure(self):
        self.conn.connect.side_effect = socket.gaierror(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.test())
        self.outcome('failed', 'NT-DNS')
        self.assertEqual(self.conn.connect.call_count, 2)
        self.conn.request.assert_not_called()

    def test_live_dns_failure_has_no_retry(self):
        self.conn.connect.side_effect = socket.gaierror(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.send(LIVE))
        self.outcome('failed', 'NT-DNS')
        self.conn.connect.assert_called_once()
        self.conn.request.assert_not_called()

    def test_tls_error_is_redacted_and_never_retried(self):
        self.conn.connect.side_effect = ssl.SSLError(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.test())
        self.outcome('failed', 'NT-TLS')
        self.conn.connect.assert_called_once()
        self.conn.request.assert_not_called()

    def test_bad_certificate_does_not_disable_tls_verification(self):
        self.conn.connect.side_effect = ssl.SSLCertVerificationError(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.test())
        self.outcome('failed', 'NT-CERT')
        self.https.assert_called_once()
        ctx = self.https.call_args.kwargs['context']
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.conn.request.assert_not_called()

    def test_manual_timeout_during_upload_is_not_retried(self):
        self.conn.request.side_effect = TimeoutError(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.test(2))
        self.outcome('failed', 'NT-TIME', True)
        self.https.assert_called_once()
        self.conn.request.assert_called_once()

    def test_manual_timeout_waiting_for_response_is_not_retried(self):
        self.conn.getresponse.side_effect = TimeoutError(SECRET)
        self.push.enable(TOPIC)
        self.assertTrue(self.push.test())
        self.outcome('failed', 'NT-TIME', True)
        self.https.assert_called_once()
        self.conn.request.assert_called_once()

    def test_no_redirect_and_no_http_error_details(self):
        self.push.enable(TOPIC)
        for kind, code in enumerate((302, 307, 403, 503), 1):
            with self.subTest(code=code):
                self.reply.status = code
                self.reply.read.return_value = SECRET.encode()
                self.reply.getheader.return_value = 'https://invalid.example/' + TOPIC
                event = dict(label_id=kind, label=('door_knock','doorbell','alarm','baby_cry')[kind-1])
                self.assertTrue(self.push.send(event))
                self.outcome('failed', 'NT-HTTP-' + str(code), True)
                self.assertEqual(self.https.call_count, kind)
                self.assertEqual(self.conn.request.call_count, kind)
                self.assertEqual(self.https.call_args.args, ('ntfy.sh',))
                self.assertEqual(self.conn.request.call_args.args, ('POST','/'))
        self.reply.read.assert_not_called()

    def test_publish_429_pauses_health_and_notifications(self):
        self.push.enable(TOPIC)
        self.reply.status = 429
        self.assertTrue(self.push.test())
        self.outcome('limited')
        self.assertGreater(self.push.layout()['serverWait'], 0)
        self.assertFalse(self.push.send(LIVE))
        self.assertFalse(self.push.check_server())
        self.conn.request.assert_called_once()
        self.reply.read.assert_not_called()

    def test_no_opt_in_no_health_check_or_upload(self):
        with self.assertRaises(ValueError):
            self.push.check_server()
        self.assertFalse(self.push.probe())
        self.assertFalse(self.push.send(LIVE))
        self.https.assert_not_called()

    def test_health_get_has_no_topic_or_payload(self):
        self.push.enable(TOPIC)
        self.reply.read.return_value = b'{"healthy":true}'
        self.assertTrue(self.push.check_server())
        self.wait(lambda: not self.push.layout()['checking'])
        self.assertEqual(self.push.layout()['health'], 'ok')
        self.assertEqual(self.push.status()['status'], 'ready')
        self.assertFalse(self.push.check_server())
        self.https.assert_called_once()
        self.conn.request.assert_called_once()
        args, kw = self.conn.request.call_args
        self.assertEqual(args, ('GET', '/v1/health'))
        self.assertEqual(set(kw), {'headers'})
        self.assertEqual(set(kw['headers']), {'Accept','User-Agent'})
        self.assertNotIn(TOPIC, repr(self.https.mock_calls))
        self.conn.close.assert_called_once()

    def test_health_429_is_redacted_and_prevents_post(self):
        self.push.enable(TOPIC)
        self.reply.status = 429
        self.reply.read.return_value = SECRET.encode()
        self.assertTrue(self.push.check_server())
        self.wait(lambda: not self.push.layout()['checking'])
        self.assertEqual(self.push.layout()['health'], 'NT-HTTP-429')
        self.assertGreater(self.push.layout()['serverWait'], 0)
        self.assertNotIn(TOPIC, repr(self.push.layout()))
        self.assertFalse(self.push.test())
        self.assertFalse(self.push.send(LIVE))
        self.conn.request.assert_called_once()
        self.reply.read.assert_not_called()

    def test_disable_while_connecting_cancels_both_paths(self):
        self.push.enable(TOPIC)
        connected = threading.Barrier(3, timeout=3)
        release = threading.Event()
        def pause():
            connected.wait()
            release.wait(3)
        self.conn.connect.side_effect = pause
        try:
            self.assertTrue(self.push.check_server())
            self.assertTrue(self.push.test())
            connected.wait()
            self.push.disable()
        finally:
            release.set()
        self.wait(lambda: self.conn.close.call_count == 2 and not self.push.layout()['checking'])
        self.assertEqual(self.push.layout()['health'], '')
        self.assertEqual(self.push.status(), dict(status='off', enabled=False, label=0))
        self.conn.request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
