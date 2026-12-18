"""Offline checks for Bark symbol choices. No broker, hardware or real pushes."""
import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import bridge


class SymbolTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, HOME=home.name, USERPROFILE=home.name,
                         LOCALAPPDATA=home.name)
        env.start()
        self.addCleanup(env.stop)
        self.path = bridge._default_keyfile().with_name('bark-symbols.json')
        http = patch('watchpush.http.client.HTTPSConnection')
        self.https = http.start()
        self.addCleanup(http.stop)
        self.conn = self.https.return_value
        self.conn.getresponse.return_value.status = 200
        self.link = self.new_link()

    def new_link(self):
        with patch.object(bridge, 'Bus'):
            link = bridge.Link()
        self.addCleanup(link.bus.close)
        self.addCleanup(link.watch.close)
        return link

    def enable(self):
        self.key = 'OfflineTestDevice'
        self.conn.getresponse.return_value.read.return_value = b'{"code":200}'
        self.link.watch_action(dict(action='enable', consent=True, key=self.key, remember=False))

    def posted(self, number):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.link.watch.status()['status'] == 'accepted':
                break
            time.sleep(.005)
        self.assertEqual(self.link.watch.status()['status'], 'accepted')
        self.assertEqual(self.conn.request.call_count, number)
        data = json.loads(self.conn.request.call_args.kwargs['body'])
        self.assertEqual(set(data), {'title', 'body', 'device_key', 'level', 'group'})
        self.assertEqual(data['device_key'], self.key)
        return data

    def test_default_and_corrupt_settings(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for raw in (None, b'{', b'\xff', b'["emoji"]', b'["x","x","x","x"]'):
            with self.subTest(raw=raw):
                if raw is not None:
                    self.path.write_bytes(raw)
                fresh = self.new_link()
                opts = fresh.watch.layout()
                self.assertEqual(opts['style'], 'plain')
                self.assertEqual(opts['choices'], ['plain'] * 4)
                self.assertEqual(opts['marks'], [''] * 5)
                self.assertEqual(opts['bodyMarks'], [''] * 5)
                self.assertFalse(fresh.watch.status()['enabled'])
        self.https.assert_not_called()

    def test_mixed_settings_survive_restart_without_consent(self):
        self.enable()
        chosen = ['symbol', 'emoji_body', 'plain', 'symbol_body']
        self.link.watch_action(dict(action='symbols', choices=chosen))
        self.assertNotIn(self.key, self.path.read_text(encoding='utf-8'))
        self.link.watch.close()
        fresh = self.new_link()
        opts = fresh.watch.layout()
        self.assertEqual(opts['choices'], chosen)
        self.assertEqual(opts['marks'], ['', '✊', '', '', ''])
        self.assertEqual(opts['bodyMarks'], ['', '', '🔔', '', '☹'])
        self.assertFalse(fresh.watch.status()['enabled'])
        with self.assertRaises(ValueError):
            fresh.watch_action(dict(action='probe'))
        self.https.assert_not_called()

    def test_bad_choice_never_overwrites_good_settings(self):
        chosen = ['symbol'] * 4
        self.link.watch_action(dict(action='symbols', choices=chosen))
        before = self.path.read_bytes()
        self.assertEqual(self.link.watch.layout()['marks'], ['', '✊', '♫', '⏰', '☹'])
        for value in (None, {}, True, 'abcd', [], chosen[:3], chosen + ['emoji'],
                      ['emoji', 'plain', 'simple', 'plain_body'],
                      ['symbol', True, 'plain', 'emoji'], [None] * 4, [[]] * 4):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.link.watch_action(dict(action='symbols', choices=value))
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.link.watch.layout()['choices'], chosen)
        self.https.assert_not_called()

    def test_manual_actions_cannot_send_even_with_consent(self):
        self.enable()
        for msg in [dict(action='probe'), dict(action='probe', message='untrusted'),
                    dict(action='test', sample=2), dict(action='phone_test')]:
            with self.assertRaises(ValueError):
                self.link.watch_action(msg)
        self.assertEqual(self.link.last, 0)
        self.assertFalse(self.link.queue)
        self.https.assert_not_called()

    def test_style_reset_updates_all_four_choices(self):
        self.link.watch_action(dict(action='style', style='simple'))
        fresh = self.new_link()
        self.assertEqual(fresh.watch.layout()['choices'], ['simple'] * 4)
        self.assertFalse(fresh.watch.status()['enabled'])
        self.https.assert_not_called()

    def test_mixed_live_titles_and_bodies(self):
        self.enable()
        self.link.watch_action(dict(action='symbols',
                                    choices=['emoji', 'emoji_body', 'symbol', 'symbol_body']))
        for index, (name, mark, field) in enumerate([
                ('Qapı döyülür', '🚪', 'title'), ('Qapı zəngi çalır', '🔔', 'body'),
                ('Siqnal səslənir', '⏰', 'title'), ('Körpə ağlayır', '☹', 'body')], 1):
            self.assertTrue(self.link.watch.send(dict(label_id=index, label=bridge.NAMES[index])))
            data = self.posted(index)
            self.assertIn(name, data['title'])
            self.assertEqual(data['title'], self.link.watch.layout()['titles'][index])
            self.assertIn(mark, data[field])
            self.assertNotIn(mark, data['body' if field == 'title' else 'title'])
            self.assertNotIn('SINAQ', data['title'])


if __name__ == '__main__':
    unittest.main()
