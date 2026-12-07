import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pymupdf as pdf
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from folio.app import GUIDE, Reader


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        settings = self.folder / 'state.ini'
        factory = patch('folio.app.QSettings', side_effect=lambda *_: QSettings(str(settings), QSettings.IniFormat))
        factory.start()
        self.addCleanup(factory.stop)
        offline = QSettings(str(settings), QSettings.IniFormat)
        offline.setValue('checkUpdates', False)  # the tests do not ask the network for releases
        offline.sync()
        # A failed open would otherwise wait forever on a modal dialog.
        dialog = patch.object(Reader,'issue',side_effect=lambda message: self.fail(message))
        dialog.start()
        self.addCleanup(dialog.stop)
        self.pdf = self.folder / 'A book.pdf'
        with pdf.open() as doc:
            for n in range(6):
                page = doc.new_page()
                page.insert_text((20, 50), f'Page {n+1}. Another sentence.')
                page.insert_text((20, 550), 'Further down the page.')
            doc.save(self.pdf)

    def open(self, path=None):
        reader = Reader(path)
        reader.show()
        self.app.processEvents()
        return reader

    def test_reading_view_and_audio_resume_independently(self):
        first = self.open(self.pdf)
        first.player.voice = first.voices.currentData()
        first.player.speed = first.speed.currentData()
        first.save_audio(1, 8, 1230)
        first.pages.restore_position((4, .35))
        first.close()

        reader = self.open()
        try:
            self.assertEqual(reader.book.path, self.pdf.resolve())  # the book keeps the full path
            page, fraction = reader.pages.position()
            self.assertEqual(page, 4)
            self.assertAlmostEqual(fraction, .35, places=2)
            self.assertEqual(reader.player.state, 'idle')
            with patch.object(reader, 'read_book') as play:
                reader.toggle()
                play.assert_called_with((1, 8), 1230)
                reader.speed.setCurrentIndex(reader.speed.findData(1.5))
                reader.continue_book()
                play.assert_called_with((1, 8), 0)
        finally:
            reader.close()

    def test_reading_without_audio_resumes_at_visible_text(self):
        reader = self.open(self.pdf)
        reader.pages.restore_position((2, .48))
        reader.close()
        reader = self.open()
        try:
            start = reader.book.layout(2).text.index('Further down')
            with patch.object(reader, 'read_book') as play:
                reader.toggle()
                play.assert_called_once_with((2, start))
        finally:
            reader.close()

    def test_explicit_open_switch_and_legacy_bookmark(self):
        reader = self.open(self.pdf)
        reader.pages.restore_position((2, .45))
        reader.settings.setValue(reader.key, '1,8')
        reader.open_book(GUIDE)
        reader.close()
        reader = self.open(self.pdf)
        try:
            self.assertEqual(reader.resume, (1, 8))
            self.assertEqual(reader.pages.position()[0], 2)
            reader.completed('book')
        finally:
            reader.close()
        reader = self.open()
        try:
            self.assertTrue(reader.finished_book)
            self.assertIsNone(reader.resume)
            self.assertEqual(reader.pages.position()[0], 2)
        finally:
            reader.close()

    def test_missing_last_book_falls_back_to_guide(self):
        self.open(self.pdf).close()
        self.pdf.unlink()
        reader = self.open()
        try:
            self.assertEqual(reader.book.path, GUIDE)
        finally:
            reader.close()
