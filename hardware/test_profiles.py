"""Balans+Fon profiles on the PC MQTT bridge. No hardware or network calls."""
import unittest
from unittest.mock import Mock
from bridge import Link


class ProfileGate(unittest.TestCase):
    def setUp(self):
        self.link = Link()
        self.link.bus = Mock(ready=True)
        self.link.bus.publish.side_effect = self.link.receive

    def detect(self, label, score, profile='live', **extra):
        return self.link.pc(dict(live=True, label=label, score=score, profile=profile, **extra))

    def test_live_minimum_before_cooldown_or_rounding(self):
        for label, floor in ((3, .85), (4, .90)):
            self.detect(label, floor - .00000001)
            self.assertNotIn(label, self.link.cooldowns)
            self.assertEqual(self.detect(label, floor)['label'], label)
            self.assertEqual(self.link.queue[-1][1]['model_version'], 'D0-243-BalansFon-live')

    def test_door_filters_are_optional(self):
        self.assertEqual(self.detect(2, .57)['last'], 0)
        self.assertEqual(self.detect(1, .96)['last'], 0)
        self.assertEqual(self.detect(2, .59999999, 'validation')['last'], 0)
        self.assertEqual(self.detect(2, .60, 'validation')['label'], 2)
        self.assertEqual(self.detect(1, .50, 'validation')['label'], 1)
        self.assertEqual(self.link.queue[-1][1]['model_version'], 'D0-243-BalansFon-validation')

    def test_invalid_profile_rejected(self):
        for invalid in ('', 'abc', 'v32', 'free', 'plus', [], None, True):
            with self.assertRaises(ValueError):
                self.detect(3, .91, invalid)
        with self.assertRaises(ValueError):
            self.detect(1, .98, 'validation', knock={})
        self.link.bus.publish.assert_not_called()

    def test_validation_profile(self):
        self.assertEqual(self.detect(3, .84999999, 'validation')['last'], 0)
        self.assertEqual(self.detect(3, .85, 'validation')['label'], 3)
        self.assertEqual(self.detect(4, .31, 'validation')['label'], 4)
        self.assertEqual(self.link.queue[-1][1]['model_version'], 'D0-243-BalansFon-validation')


if __name__ == '__main__':
    unittest.main()
