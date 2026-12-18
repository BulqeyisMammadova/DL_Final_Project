"""A raw prediction alone must never reach the phone as a confirmed knock."""
import json
import unittest
from unittest.mock import Mock

from bridge import Link


class KnockGate(unittest.TestCase):
    def setUp(self):
        self.link = Link()
        self.link.bus = Mock(ready=True)
        self.link.bus.publish.side_effect = self.link.receive
        self.knock = dict(hits=3, spanMs=2500, maxGapMs=1500, supportMs=480)
        self.event = dict(live=True, label=1, score=.50, knock=self.knock)

    def test_bad_or_missing_evidence_never_starts_cooldown(self):
        self.link.pc(dict(live=True, label=1, score=.999))
        for evidence in (None, [], {}, dict(self.knock, extra=0),
                         dict(self.knock, hits=True), dict(self.knock, spanMs=2500.0),
                         dict(self.knock, hits=2), dict(self.knock, spanMs=2501),
                         dict(self.knock, maxGapMs=1501), dict(self.knock, maxGapMs=1200),
                         dict(self.knock, hits=25), dict(self.knock, supportMs=479),
                         dict(self.knock, supportMs=1441)):
            with self.subTest(evidence=evidence):
                self.assertEqual(self.link.pc(dict(self.event, knock=evidence))['last'], 0)
        self.link.bus.publish.assert_not_called()
        self.assertFalse(self.link.pending)
        self.assertNotIn(1, self.link.cooldowns)

    def test_quick_four(self):
        self.event['knock'] = dict(hits=4, spanMs=900, maxGapMs=300, supportMs=480)
        self.assertEqual(self.link.pc(self.event)['label'], 1)
        self.link.bus.publish.assert_called_once()

    def test_boundary_and_repeat(self):
        self.assertLessEqual(len(json.dumps(self.event).encode()), 160)
        with self.assertRaises(ValueError):
            self.link.pc(dict(self.event, score=.49999))
        with self.assertRaises(ValueError):
            self.link.pc(dict(self.event, label=2, score=.98))
        self.assertEqual(self.link.pc(self.event)['label'], 1)
        self.link.pc(self.event)
        self.link.bus.publish.assert_called_once()
        event = self.link.bus.publish.call_args.args[0]
        self.assertEqual((event['label'], event['score']), ('door_knock', .50))
        self.assertNotIn('knock', event)


if __name__ == '__main__':
    unittest.main()
