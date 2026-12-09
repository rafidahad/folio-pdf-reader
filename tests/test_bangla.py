"""Tests for Bangladeshi VITS ONNX integration, Bangla normalization, and auto language detection."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import pymupdf as pdf  # noqa: E402

from folio.app import Reader  # noqa: E402
from folio.bangla import (  # noqa: E402
    BANGLA_SAMPLE_TEXT,
    BANGLA_VOICE_ID,
    bangla_vits_available,
    int_to_bangla,
    is_bangla_book,
    is_bangla_text,
    normalize_bangla_for_tts,
)
from folio.book import Book  # noqa: E402
from folio.export import export  # noqa: E402
from folio.voice import BUILTIN_VOICES, DEFAULT_VOICE, Narrator  # noqa: E402


class BanglaSupportTests(unittest.TestCase):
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
        cfg = QSettings(str(settings), QSettings.IniFormat)
        cfg.setValue('checkUpdates', False)
        cfg.setValue('onboardingComplete', True)
        cfg.sync()
        dialog = patch.object(Reader, 'issue', side_effect=lambda message: self.fail(message))
        dialog.start()
        self.addCleanup(dialog.stop)

    def test_bangla_text_detection(self):
        self.assertTrue(is_bangla_text('ঢাকা বাংলাদেশের রাজধানী।'))
        self.assertTrue(is_bangla_text('Folio দিয়ে PDF ও Word ফাইল বাংলায় পড়া যায়।'))
        self.assertTrue(is_bangla_text('হ্যালো'))
        self.assertFalse(is_bangla_text(''))
        self.assertFalse(is_bangla_text('Folio is an offline English PDF reader.'))
        self.assertFalse(is_bangla_text('This long English paragraph mentions বাংলা once for illustration only.'))

    def test_bangla_normalizer_handles_numerals_currency_and_latin_terms(self):
        self.assertEqual(int_to_bangla(2022), 'দুই হাজার বাইশ')
        self.assertEqual(int_to_bangla(5000), 'পাঁচ হাজার')
        self.assertEqual(int_to_bangla(17), 'সতেরো')
        norm = normalize_bangla_for_tts(
            '২০২২ সালের ২৫শে জুন ২১টি জেলায় ৳৫,০০০-এর PDF, Word, API ও Folio-র ৫০% কাজ হয়েছে।'
        )
        for expected in ('দুই হাজার বাইশ', 'পঁচিশে', 'একুশটি', 'পাঁচ হাজার', 'টাকা', 'পিডিএফ', 'ওয়ার্ড', 'এপিআই', 'ফোলিওর', 'পঞ্চাশ', 'শতাংশ'):
            self.assertIn(expected, norm)
        self.assertFalse(any(ch.isascii() and ch.isalnum() for ch in norm))

    @unittest.skipUnless(bangla_vits_available(), 'Bangladeshi VITS ONNX model not installed')
    def test_bangla_vits_onnx_narrator_synthesizes_and_exports_m4b(self):
        self.assertIn(BANGLA_VOICE_ID, BUILTIN_VOICES)
        narrator = Narrator(BANGLA_VOICE_ID, low_ram=True)
        self.assertTrue(narrator.is_bangla)
        self.assertEqual(narrator.rate, 22050)

        # Short edge case (1 char) + normalized numerals/English + speed scaling.
        wav_path = self.folder / 'sample.wav'
        frames = narrator.write('ঢাকা বাংলাদেশের রাজধানী। ২০২৬ সালে PDF পড়ুন।', wav_path, speed=1.2)
        self.assertGreater(frames, 22050)
        with wave.open(str(wav_path), 'rb') as wf:
            self.assertEqual(wf.getframerate(), 22050)
            self.assertEqual(wf.getnchannels(), 1)
        tiny_pcm = b''.join(narrator.samples('ক', speed=1.0))
        self.assertGreater(len(tiny_pcm), 0)

        # Full Folio audiobook (.m4b) export on a Bangla Markdown document.
        md_path = self.folder / 'bangla_note.md'
        md_path.write_text('# বাংলা অডিওবুক\n\nঢাকা বাংলাদেশের রাজধানী।', encoding='utf-8')
        book = Book(md_path)
        try:
            self.assertTrue(is_bangla_book(book))
            out_dir = self.folder / 'export'
            out_dir.mkdir()
            export(narrator, book, 1.0, out_dir, lambda p, n: None)
            self.assertTrue((out_dir / 'book.m4b').is_file())
            self.assertGreater((out_dir / 'book.m4b').stat().st_size, 2000)
        finally:
            book.close()

    @unittest.skipUnless(bangla_vits_available(), 'Bangladeshi VITS ONNX model not installed')
    def test_reader_auto_selects_bangla_vits_and_restores_english_voice(self):
        bn_doc = self.folder / 'bangla.md'
        bn_doc.write_text('# বাংলাদেশের নদী\n\nঢাকা বাংলাদেশের রাজধানী। পদ্মা আমাদের প্রধান নদী।', encoding='utf-8')
        en_doc = self.folder / 'english.md'
        en_doc.write_text('# Reading Notes\n\nListening makes long documents effortless to study.', encoding='utf-8')

        reader = Reader()
        self.addCleanup(reader.close)
        self.assertEqual(reader.voices.currentData(), DEFAULT_VOICE)
        self.assertEqual(reader.saved_voice, DEFAULT_VOICE)

        # Opening a Bangla document auto-selects Bangladeshi VITS without overwriting saved English default.
        reader.open_book(bn_doc)
        self.assertEqual(reader.voices.currentData(), BANGLA_VOICE_ID)
        self.assertEqual(reader.saved_voice, DEFAULT_VOICE)
        self.assertIn('Bangladeshi VITS', reader.status.text())

        # Changing playback speed while on a Bangla document preserves the saved English default voice.
        reader.speed.setCurrentIndex(reader.speed.findData(1.25))
        reader.settings_changed()
        self.assertEqual(reader.saved_voice, DEFAULT_VOICE)

        # Switching back to an English document restores the user's English voice automatically.
        reader.open_book(en_doc)
        self.assertEqual(reader.voices.currentData(), DEFAULT_VOICE)

        # Pasting Bangla text in Paste & Listen also auto-selects Bangladeshi VITS.
        with patch.object(reader.player, 'start_segments') as play_mock:
            reader.play_paste('আজকের আবহাওয়া খুব সুন্দর। একটি PDF ফাইল পড়ে শোনাও।')
        play_mock.assert_called_once()
        _segs, voice, _rate = play_mock.call_args.args
        self.assertEqual(voice, BANGLA_VOICE_ID)
        self.assertEqual(reader.voices.currentData(), BANGLA_VOICE_ID)

        # Pasting English text afterward restores the English default voice.
        with patch.object(reader.player, 'start_segments') as play_mock2:
            reader.play_paste('Hello world. Back to English narration.')
        self.assertEqual(play_mock2.call_args.args[1], DEFAULT_VOICE)

        # Previewing Bangladeshi VITS uses the Bangla greeting sample.
        with patch.object(reader.player, 'start_segments') as preview_mock:
            reader.preview_voice(BANGLA_VOICE_ID, 1.0)
        self.assertEqual(preview_mock.call_args.args[0][0].text, BANGLA_SAMPLE_TEXT)
        self.assertEqual(preview_mock.call_args.args[1], BANGLA_VOICE_ID)

    def test_paste_view_selection_popup_works_in_edit_and_md_preview(self):
        reader = Reader()
        self.addCleanup(reader.close)
        reader.resize(1100, 760)
        reader.show()
        reader.show_screen('paste')
        self.app.processEvents()

        # 1. Edit mode: select a middle Bangla sentence -> Play selection popup appears & plays only that span.
        text = 'প্রথম বাক্য এখানে আছে।\n\nদ্বিতীয় বাক্য নির্বাচন করা হলো।\n\nতৃতীয় বাক্য শেষে।'
        reader.paste_view.editor.setPlainText(text)
        reader.paste_view.set_view_mode('edit')
        self.assertFalse(reader.paste_view.selection_btn.isVisible())

        start = text.index('দ্বিতীয়')
        end = text.index('হলো।') + len('হলো।')
        cur = reader.paste_view.editor.textCursor()
        cur.setPosition(start)
        cur.setPosition(end, QTextCursor.KeepAnchor)
        reader.paste_view.editor.setTextCursor(cur)
        self.app.processEvents()

        self.assertTrue(reader.paste_view.selection_btn.isVisible())
        with patch.object(reader.player, 'start_segments') as play_mock:
            reader.paste_view.selection_btn.click()
        play_mock.assert_called_once()
        segs, voice, _rate = play_mock.call_args.args
        self.assertEqual([s.text for s in segs], ['দ্বিতীয় বাক্য নির্বাচন করা হলো।'])
        self.assertEqual(segs[0].start, start)
        if bangla_vits_available():
            self.assertEqual(voice, BANGLA_VOICE_ID)

        # Clearing selection hides the floating popup.
        cur.clearSelection()
        reader.paste_view.editor.setTextCursor(cur)
        self.app.processEvents()
        self.assertFalse(reader.paste_view.selection_btn.isVisible())

        # 2. MD Preview mode: select a phrase inside rendered Markdown -> popup appears & plays only that phrase.
        md = '# Heading One\n\nThis **highlighted section** plays cleanly.\n\n---\n\nAnother paragraph.'
        reader.paste_view.editor.setPlainText(md)
        reader.paste_view.set_view_mode('preview')
        self.app.processEvents()
        plain = reader.paste_view.preview.toPlainText()
        p_start = plain.index('highlighted section')
        p_end = p_start + len('highlighted section')
        pcur = reader.paste_view.preview.textCursor()
        pcur.setPosition(p_start)
        pcur.setPosition(p_end, QTextCursor.KeepAnchor)
        reader.paste_view.preview.setTextCursor(pcur)
        self.app.processEvents()

        self.assertTrue(reader.paste_view.selection_btn.isVisible())
        with patch.object(reader.player, 'start_segments') as play_mock2:
            reader.paste_view.selection_btn.click()
        play_mock2.assert_called_once()
        segs2, _voice2, _rate2 = play_mock2.call_args.args
        self.assertEqual([s.text for s in segs2], ['highlighted section'])

    def test_bangla_md_and_docx_support_subline_selection_and_play_selection_popup(self):
        from tests.test_documents import write_sample_docx

        sample_md = Path('samples/bangla/bangladesh_digital_reading.md')
        sample_docx = Path('samples/bangla/bangladesh_digital_reading.docx')
        eng_docx = self.folder / 'english.docx'
        write_sample_docx(eng_docx)

        reader = Reader()
        self.addCleanup(reader.close)
        reader.resize(1100, 800)
        reader.show()

        for doc_path in (sample_md, sample_docx, eng_docx):
            if not doc_path.is_file():
                continue
            with self.subTest(doc=doc_path.name):
                reader.open_book(doc_path)
                reader.show_screen('reader')
                self.app.processEvents()
                lay = reader.book.layout(0)
                self.assertGreaterEqual(len(lay.lines), 2)
                if doc_path in (sample_md, sample_docx):
                    # Multi-line Bangla paragraphs must split into distinct visual lines (not 1 giant block).
                    self.assertGreater(len(lay.lines), 8)
                s, e, rect, _ = lay.lines[1]
                mapped = reader.pages.mapped(0, pdf.Rect(rect))
                p1 = reader.pages.mapFromScene(mapped.left() + 8, mapped.center().y())
                p2 = reader.pages.mapFromScene(mapped.left() + mapped.width() * 0.45, mapped.center().y())
                reader.pages.anchor = reader.pages.locate(p1)
                reader.pages.tip = reader.pages.locate(p2, True)
                sel = reader.pages.selection()
                self.assertIsNotNone(sel)
                reader.selection_changed(True)
                self.app.processEvents()
                self.assertTrue(reader.selection_btn.isVisible())

                with patch.object(reader.player, 'start') as start_mock:
                    reader.selection_btn.click()
                start_mock.assert_called_once()
                mode, start_pos, end_pos, voice, _speed, _elapsed = start_mock.call_args.args
                self.assertEqual(mode, 'selection')
                passages = list(lay.passages(0, start_pos[1], end_pos[1]))
                self.assertTrue(passages)
                self.assertLess(len(passages[0].text), len(lay.text))


if __name__ == '__main__':
    unittest.main()
