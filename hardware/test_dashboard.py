"""Guard against a dashboard from an earlier HomeSound package."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import bridge
from bf_weights import MODEL_SHA, SEEDS, head_bytes, selected_checkpoints


class BalansFonBundle(TestCase):
    def test_reject_old_or_missing_panel(self):
        with TemporaryDirectory() as tmp, patch.object(bridge, 'HOME', Path(tmp)):
            pc = Path(tmp) / 'pc'
            pc.mkdir()
            self.assertRaises(RuntimeError, bridge.check_dashboard)
            (pc / 'app.html').write_bytes(b'Free')
            self.assertRaises(RuntimeError, bridge.check_dashboard)
            (pc / 'app.html').write_text(MODEL_SHA)
            bridge.check_dashboard()

    def test_three_exact_heads(self):
        folder = Path(__file__).resolve().parent / 'balans_fon'
        models = dict(selected_checkpoints(folder))
        self.assertEqual(tuple(models), SEEDS)
        for seed, blob in models.items():
            self.assertEqual(len(head_bytes(blob, seed)), (256*1024 + 256 + 5*256 + 5) * 4)
            with self.assertRaises(ValueError):
                head_bytes(blob[:-1], seed)
