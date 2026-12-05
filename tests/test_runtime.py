import subprocess
import sys
import unittest

from PySide6.QtCore import QCoreApplication, QProcess

from folio.runtime import ICON, ROOT, worker_command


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


if __name__ == '__main__':
    unittest.main()
