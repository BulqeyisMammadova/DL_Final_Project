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
            dashboard = pc / 'app.html'
            dashboard.write_text(MODEL_SHA)
            self.assertRaises(RuntimeError, bridge.check_dashboard)
            self.assertEqual(dashboard.read_text(), MODEL_SHA)
            dashboard.write_text(MODEL_SHA + '<input id="wsKey"><button id="wsEnable">')
            bridge.check_dashboard()

    def test_optional_report_requires_verified_bytes(self):
        import import_release as release
        from hashlib import sha256
        from zipfile import ZipFile
        body = b'<html><head></head></html>'
        with TemporaryDirectory() as tmp, patch.object(release, 'ASSETS', {}):
            root = Path(tmp)
            with ZipFile(root / 'report.zip', 'w') as z:
                z.writestr('results.html', body)
            self.assertRaises(ValueError, release.install, root / 'report.zip', root)
            self.assertFalse((root / 'results.html').exists())
            with patch.object(release, 'REPORTS', {sha256(body).hexdigest()}):
                release.install(root / 'report.zip', root)
                self.assertEqual((root / 'results.html').read_bytes(), body)
                (root / 'results.html').write_bytes(b'local')
                release.install(root / 'report.zip', root)
                self.assertEqual((root / 'results.html').read_bytes(), b'local')

    def test_three_exact_heads(self):
        folder = Path(__file__).resolve().parent / 'balans_fon'
        models = dict(selected_checkpoints(folder))
        self.assertEqual(tuple(models), SEEDS)
        for seed, blob in models.items():
            self.assertEqual(len(head_bytes(blob, seed)), (256*1024 + 256 + 5*256 + 5) * 4)
            with self.assertRaises(ValueError):
                head_bytes(blob[:-1], seed)

    def test_legacy_upgrade_keeps_backup_and_checks_output(self):
        from hashlib import sha256
        import import_release as release

        old = b'old<pre id="license">live:[0,.5,.9,.85,.75]</pre><script>old</script>'
        new = b'new<pre id="license">live:[0,.5,.9,.85,.9]</pre><script>client</script>'
        digest = sha256(old).hexdigest()
        with TemporaryDirectory() as tmp, patch.object(release, 'PREVIOUS', {digest}), \
                patch.dict(release.ASSETS, {'pc/app.html': sha256(new).hexdigest()}):
            path = Path(tmp) / 'app.html'
            path.write_bytes(old)
            path.with_name('index.html').write_bytes(
                b'new<pre id="license">placeholder</pre><script>__APP__</script>')
            client = path.with_name('bark-client.js')
            client.write_bytes(b'incorrect')
            self.assertRaises(RuntimeError, release.upgrade_dashboard, path, old)
            self.assertEqual(path.read_bytes(), old)
            client.write_bytes(b'client')
            release.upgrade_dashboard(path, old)
            self.assertEqual(path.read_bytes(), new)
            self.assertEqual(path.with_name('app.html.backup-' + digest[:12]).read_bytes(), old)
