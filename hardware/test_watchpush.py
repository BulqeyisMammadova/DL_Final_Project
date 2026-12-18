"""Offline checks. No socket is opened, no notifications leave this process."""
import json
import ssl
import threading
import time
import unittest
from unittest.mock import patch

from watchpush import WatchPush


KEY = 'OfflineTestDevice'
SOUNDS = ('other', 'door_knock', 'doorbell', 'alarm', 'baby_cry')


def live(kind):
    return dict(label_id=kind, label=SOUNDS[kind], score=.97, event_id='not-for-upload')


class WatchPushTests(unittest.TestCase):
    def setUp(self):
        mocked = patch('watchpush.http.client.HTTPSConnection')
        self.https = mocked.start()
        self.addCleanup(mocked.stop)
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"code":200}'
        self.push = WatchPush()
        self.addCleanup(self.push.close)

    def wait_for(self, state):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.push.status()['status'] == state:
                return
            time.sleep(.005)
        self.fail(str(self.push.status()))

    def hold_tls(self):
        entered, release = threading.Event(), threading.Event()
        def wait():
            entered.set()
            release.wait(3)
        self.conn.connect.side_effect = wait
        self.addCleanup(release.set)
        return entered, release

    def test_default_off_and_validation(self):
        self.assertEqual(self.push.status(), dict(enabled=False, status='off', label=0))
        self.assertFalse(self.push.send(live(2)))
        for key in [None, 3, '', 'random', 'hs-' + 'a' * 32, KEY + '/x', 'https://invalid.example/' + KEY]:
            with self.assertRaises(ValueError):
                self.push.enable(key)
        self.push.enable(KEY)
        for invalid in [None, {}, live(0), dict(test=True, type='connection_check'),
                        dict(live(2), live=False), dict(live(1), label_id=True),
                        dict(live(4), test=True), dict(live(2), label='alarm'),
                        dict(live(4), label_id=5), dict(live(1), type='preview')]:
            self.assertFalse(self.push.send(invalid))
        self.assertEqual(self.push.status(), dict(enabled=True, status='ready', label=0))
        self.https.assert_not_called()

    def test_only_short_text_sent(self):
        self.push.enable(KEY)
        self.push.set_style('emoji')
        for kind, title in enumerate(['🚪 Qapı döyülür', '🔔 Qapı zəngi çalır', '🚨 Siqnal səslənir', '👶 Körpə ağlayır'], 1):
            self.assertTrue(self.push.send(dict(live(kind), audio=b'secret', url='private')))
            self.wait_for('accepted')
            self.assertEqual(self.push.status(), dict(enabled=True, status='accepted', label=kind))
            self.assertEqual(self.https.call_args.args, ('api.day.app',))
            context = self.https.call_args.kwargs['context']
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            args, kwargs = self.conn.request.call_args
            self.assertEqual(args, ('POST', '/push'))
            self.assertEqual(kwargs['headers']['Content-Type'], 'application/json; charset=utf-8')
            data = json.loads(kwargs['body'])
            self.assertRegex(data.pop('body'), r'^HomeSound · [0-9]{2}:[0-9]{2}:[0-9]{2}$')
            self.assertEqual(data, dict(device_key=KEY, title=title, level='active', group='HomeSound'))
        self.assertEqual(self.conn.close.call_count, 4)

    def test_cooldown_is_per_sound(self):
        self.push.enable(KEY)
        self.assertTrue(self.push.send(live(1)))
        self.wait_for('accepted')
        self.assertFalse(self.push.send(live(1)))
        self.assertEqual(self.push.status()['status'], 'limited')
        self.assertTrue(self.push.send(live(2)))
        self.wait_for('accepted')
        self.assertEqual(self.conn.request.call_count, 2)

    def test_disable_cancels_waiting_and_connecting(self):
        entered, release = self.hold_tls()
        self.push.enable(KEY)
        self.push.send(live(1))
        self.assertTrue(entered.wait(2))
        self.assertTrue(self.push.send(live(2)))
        self.push.disable()
        self.assertFalse(self.push.send(live(3)))
        release.set()
        self.push.close()
        self.conn.request.assert_not_called()
        self.assertEqual(self.push.status(), dict(enabled=False, status='off', label=0))

    def test_slow_first_sound_does_not_block_or_overwrite_second(self):
        entered, release = self.hold_tls()
        self.push.enable(KEY)
        self.assertTrue(self.push.send(live(1)))
        self.assertTrue(entered.wait(2))
        self.conn.connect.side_effect = None
        self.assertTrue(self.push.send(live(2)))
        self.wait_for('accepted')
        self.assertEqual(self.push.status()['label'], 2)
        release.set()
        with self.push._cv:
            self.assertTrue(self.push._cv.wait_for(lambda: not self.push._busy, timeout=2))
        self.assertEqual(self.push.layout()['lastSend']['label'], 2)
        self.assertEqual([json.loads(c.kwargs['body'])['title'] for c in self.conn.request.call_args_list],
                         ['Qapı zəngi çalır', 'Qapı döyülür'])

    def test_style_validation_and_change(self):
        self.push.enable(KEY)
        for item in ('free text', 'test', {}, True, None):
            with self.assertRaises(ValueError):
                self.push.set_style(item)
        self.push.set_style('simple')
        self.assertTrue(self.push.send(live(2)))
        self.wait_for('accepted')
        self.assertEqual(json.loads(self.conn.request.call_args.kwargs['body'])['title'], 'QAPI ZƏNGİ')
        self.push.set_style('plain')
        self.push.send(live(1))
        self.wait_for('accepted')
        self.assertEqual(json.loads(self.conn.request.call_args.kwargs['body'])['title'], 'Qapı döyülür')

    def test_all_four_visuals(self):
        for style, icons in [('emoji', '🚪🔔🚨👶'), ('symbol', '✊♫⏰☹')]:
            for suffix in ('', '_body'):
                self.push.set_style(style + suffix)
                layout = self.push.layout()
                for kind, icon in enumerate(icons, 1):
                    self.assertEqual(icon in layout['titles'][kind], not suffix)
                    self.assertEqual(icon in layout['texts'][kind], bool(suffix))

    def test_short_titles_match_preview(self):
        expected = ['', 'QAPI DÖYÜLÜR', 'QAPI ZƏNGİ', 'ALARM', 'KÖRPƏ AĞLAYIR']
        self.push.set_style('simple')
        layout = self.push.layout()
        self.push.enable(KEY)
        for kind in range(1, 5):
            with self.subTest(kind=kind):
                self.assertTrue(self.push.send(live(kind)))
                self.wait_for('accepted')
                data = json.loads(self.conn.request.call_args.kwargs['body'])
                self.assertEqual(data['title'], expected[kind])
                self.assertEqual(layout['titles'][kind], data['title'])

    def test_expired_before_upload(self):
        self.push.enable(KEY)
        with patch('watchpush._TTL', 0):
            self.push.send(live(1))
        self.wait_for('expired')
        self.conn.request.assert_not_called()

    def test_no_redirect_retry_or_false_positive(self):
        self.push.enable(KEY)
        self.response.status = 302
        self.push.send(live(1))
        self.wait_for('failed')
        self.response.status = 200
        self.response.read.return_value = b'{}'
        self.push.send(live(2))
        self.wait_for('failed')
        self.conn.getresponse.side_effect = TimeoutError('secret')
        self.push.send(live(3))
        self.wait_for('failed')
        self.assertEqual(self.conn.request.call_count, 3)
        self.assertEqual(self.push.status(), dict(enabled=True, status='failed', label=3,
                                                  issue='BK-TIME', submitted=True))

    def test_rate_limit_backoff(self):
        self.push.enable(KEY)
        self.response.status = 429
        self.push.send(live(1))
        self.wait_for('limited')
        self.assertFalse(self.push.send(live(2)))
        self.conn.request.assert_called_once()


if __name__ == '__main__':
    unittest.main()
