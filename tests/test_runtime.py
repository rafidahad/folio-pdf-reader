import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QProcess

from folio import runtime
from folio.runtime import ICON, ROOT, model_dir, worker_command


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_worker_command_reaches_folio_export(self):
        self.assertEqual(worker_command('folio.export'), (sys.executable, ['-m', 'folio.export']))

    def test_window_icon_is_bundled(self):
        self.assertTrue(ICON.is_file(), ICON)

    def test_launcher_can_be_imported_by_spawned_workers(self):
        # multiprocessing re-runs the launcher under this name; it must not start a second app.
        script = "import runpy,sys; runpy.run_path(sys.argv[1],run_name='__mp_main__')"
        result = subprocess.run([sys.executable,'-c',script,str(ROOT/'folio.pyw')],
                                capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_worker_starts_with_the_call_the_reader_makes(self):
        # Unpack the command the way folio/app.py does; a reader cannot show a launch failure.
        job = QProcess()
        job.setWorkingDirectory(str(ROOT))
        job.start(*worker_command('folio.export'))
        self.assertTrue(job.waitForStarted(10000))
        job.write(b'{"path": "missing.pdf", "password": "", "voice": "", "speed": 1, "folder": "."}\n')
        self.assertTrue(job.waitForFinished(60000))
        # The worker itself answered: it reached folio.export and reported the missing book.
        self.assertEqual(job.exitCode(),1)
        self.assertIn(b'missing.pdf',bytes(job.readAllStandardError()))

    def test_model_dir_resolves_override_flatpak_and_bundled(self):
        with tempfile.TemporaryDirectory() as tmp:
            extra = Path(tmp) / 'extra'
            extra.mkdir()
            (extra / 'kokoro-v1.0.onnx').write_bytes(b'ok')
            info = Path(tmp) / '.flatpak-info'
            info.write_text('[Application]\n', encoding='utf-8')
            with patch.dict(os.environ, {'FOLIO_MODEL_DIR': '/custom/models'}, clear=False):
                self.assertEqual(model_dir(), Path('/custom/models'))
            env = {k: v for k, v in os.environ.items() if k != 'FOLIO_MODEL_DIR'}
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(runtime, 'FLATPAK_INFO', info), \
                 patch.object(runtime, 'FLATPAK_EXTRA', extra):
                self.assertTrue(runtime.in_flatpak())
                self.assertEqual(model_dir(), extra)
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(runtime, 'FLATPAK_INFO', Path(tmp) / 'absent'):
                self.assertFalse(runtime.in_flatpak())
                self.assertEqual(model_dir(), ROOT / 'voices/kokoro')


if __name__ == '__main__':
    unittest.main()
