"""Regression checks for doorbell and baby cry publication. No network or audio."""
import unittest
from unittest.mock import Mock

from bridge import Link


class DoorbellGate(unittest.TestCase):
    def setUp(self):
        self.link = Link()
        self.link.bus = Mock(ready=True)
        self.link.bus.publish.side_effect = self.link.receive

    def detect(self, label, score):
        return self.link.pc({'live': True, 'label': label, 'score': score})

    def test_raw_score_before_rounding_and_cooldown(self):
        for score in (0.57, 0.89999, 0.89999999):
            with self.subTest(score=score):
                self.assertEqual(self.detect(2, score)['last'], 0)
                self.link.bus.publish.assert_not_called()
                self.assertFalse(self.link.pending)
                self.assertNotIn(2, self.link.cooldowns)
        self.assertEqual(self.detect(2, 0.90)['label'], 2)
        self.link.bus.publish.assert_called_once()
        event = self.link.bus.publish.call_args.args[0]
        self.assertEqual((event['label'], event['score']), ('doorbell', 0.90))
        self.detect(2, 0.99)
        self.link.bus.publish.assert_called_once()

    def test_baby_threshold_precedes_rounding_and_cooldown(self):
        for score in (0.442, 0.75, 0.89999, 0.89999999):
            with self.subTest(score=score):
                self.assertEqual(self.detect(4, score)['last'], 0)
                self.link.bus.publish.assert_not_called()
                self.assertFalse(self.link.pending)
                self.assertNotIn(4, self.link.cooldowns)
        self.assertEqual(self.detect(4, 0.90)['label'], 4)
        self.link.bus.publish.assert_called_once()
        event = self.link.bus.publish.call_args.args[0]
        self.assertEqual((event['label'], event['score']), ('baby_cry', 0.90))
        self.detect(4, 0.95)
        self.link.bus.publish.assert_called_once()

    def test_unchanged_ping_and_other_classes(self):
        seq = self.link.ping()['seq']
        self.assertEqual(self.link.ping_sent, seq)
        self.assertEqual(self.link.last, 0)
        with self.assertRaises(ValueError):
            self.detect(1, 0.49)
        self.assertEqual(self.detect(1, 0.99)['last'], 0)
        self.assertEqual(self.detect(3, 0.85)['label'], 3)


if __name__ == '__main__':
    unittest.main()
