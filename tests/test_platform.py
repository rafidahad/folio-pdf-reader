"""Tests for Welcome onboarding, Home library, Paste & Listen, Settings, Themes, and RAM controls."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from folio.app import Reader  # noqa: E402
from folio.book import Passage  # noqa: E402
from folio.runtime import reclaim_memory  # noqa: E402
from folio.screens import VOICE_SAMPLE_TEXT, greeting_for  # noqa: E402
from folio.voice import KOKORO_VOICES  # noqa: E402


class PlatformTests(unittest.TestCase):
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
        offline.setValue('checkUpdates', False)
        offline.sync()
        dialog = patch.object(Reader, 'issue', side_effect=lambda message: self.fail(message))
        dialog.start()
        self.addCleanup(dialog.stop)

    def test_first_run_welcome_configures_name_theme_and_lands_on_home(self):
        reader = Reader()
        self.addCleanup(reader.close)
        self.assertEqual(reader.active_screen, 'welcome')
        # Welcome screen shows ONLY the Welcome card (no top bar or bottom transport bar).
        self.assertTrue(reader.header.isHidden())
        self.assertTrue(reader.transport.isHidden())
        # Lazy OCR pool must not spawn on startup.
        self.assertIsNone(reader.ocr_pool)

        # Voice preview on Welcome plays the expected greeting sample without showing the bottom bar
        # and without changing the Welcome card width or preview button width.
        welcome_card = reader.welcome_view.findChild(type(reader.welcome_view.preview_btn.parent()), 'welcomeCard')
        before_btn_w = reader.welcome_view.preview_btn.width()
        before_card_w = welcome_card.minimumWidth(), welcome_card.maximumWidth()
        reader.welcome_view.voice_combo.setCurrentIndex(reader.welcome_view.voice_combo.findData('kokoro:bf_emma'))
        with patch.object(reader.player, 'start_segments') as play_sample:
            reader.welcome_view.preview_btn.click()
        play_sample.assert_called_once()
        segs, voice, rate = play_sample.call_args.args
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0].text, VOICE_SAMPLE_TEXT)
        self.assertEqual(voice, 'kokoro:bf_emma')
        self.assertEqual(rate, 1.0)
        self.assertEqual((welcome_card.minimumWidth(), welcome_card.maximumWidth()), before_card_w)
        self.assertEqual(reader.welcome_view.preview_btn.width(), before_btn_w)
        self.assertTrue(reader.header.isHidden())
        self.assertTrue(reader.transport.isHidden())

        reader.welcome_view.name_input.setText('Rafid')
        reader.welcome_view.theme_combo.setCurrentIndex(reader.welcome_view.theme_combo.findData('dark'))
        reader.welcome_view.memory_combo.setCurrentIndex(reader.welcome_view.memory_combo.findData('low_ram'))
        reader.welcome_view.start_btn.click()

        self.assertEqual(reader.active_screen, 'home')
        # Home shows top navigation bar, and hides the bottom transport bar while idle.
        self.assertFalse(reader.header.isHidden())
        self.assertTrue(reader.transport.isHidden())
        self.assertEqual(reader.theme, 'dark')
        self.assertTrue(reader.pages.dark)
        self.assertEqual(reader.memory_mode, 'low_ram')
        self.assertEqual(reader.pages.max_pages, 3)
        self.assertEqual(reader.player.max_lookahead, 1)
        self.assertIn('Rafid', reader.home_view.greeting.text())
        self.assertIn('Rafid', greeting_for('Rafid'))

        # Switching to Reader or Paste shows the bottom transport bar; Settings hides it while idle.
        reader.show_screen('reader')
        self.assertFalse(reader.transport.isHidden())
        reader.show_screen('paste')
        self.assertFalse(reader.transport.isHidden())
        reader.show_screen('settings')
        self.assertTrue(reader.transport.isHidden())

        # Next launch skips welcome and lands directly on Home with persisted settings.
        reader.close()
        second = Reader()
        self.addCleanup(second.close)
        self.assertEqual(second.active_screen, 'home')
        self.assertFalse(second.header.isHidden())
        self.assertTrue(second.transport.isHidden())
        self.assertEqual(second.theme, 'dark')
        self.assertIn('Rafid', second.home_view.greeting.text())

    def test_home_tracks_recents_and_favorites_for_markdown_documents(self):
        md = self.folder / 'notes.md'
        md.write_text('# Audio Study\n\nThis note reads smoothly.', encoding='utf-8')
        reader = Reader(md)
        self.addCleanup(reader.close)
        self.assertEqual(reader.active_screen, 'reader')
        self.assertEqual(reader.book.format, 'MD')

        reader.show_screen('home')
        recents = reader._load_json_list('recentDocuments')
        self.assertEqual(len(recents), 1)
        self.assertEqual(recents[0]['title'], 'Audio Study')

        reader.toggle_favorite(str(md.resolve()))
        self.assertIn(str(md.resolve()), reader._load_json_list('favoriteDocuments'))
        reader.remove_recent(str(md.resolve()))
        self.assertEqual(reader._load_json_list('recentDocuments'), [])
        self.assertEqual(reader._load_json_list('favoriteDocuments'), [])

    def test_paste_and_listen_assigns_multi_voice_speakers_and_highlights(self):
        reader = Reader()
        self.addCleanup(reader.close)
        reader.show_screen('paste')
        chat = 'Alice: First sentence here.\nBob: Second sentence from Bob.'
        reader.paste_view.editor.setPlainText(chat)

        with patch.object(reader.player, 'start_segments') as play_segs:
            reader.play_paste(chat, chat_mode=True, multi_voice=True, cursor_pos=0)
        play_segs.assert_called_once()
        segments = play_segs.call_args.args[0]
        speaker_voices = play_segs.call_args.kwargs['speaker_voices']
        self.assertEqual(len(segments), 2)
        self.assertEqual(set(speaker_voices.keys()), {'Alice', 'Bob'})
        self.assertNotEqual(speaker_voices['Alice'], speaker_voices['Bob'])
        self.assertTrue(set(speaker_voices.values()).issubset(set(KOKORO_VOICES)))

        # Highlighting a paste passage sets an extra selection in the editor.
        reader.heard(Passage(-1, segments[1].start, segments[1].end, segments[1].text))
        self.assertEqual(len(reader.paste_view.editor.extraSelections()), 1)

        # Open pasted text in the paginated Reader.
        reader.open_paste_as_document('# Quick Note\n\nRendered cleanly.', markdown=True)
        self.assertEqual(reader.active_screen, 'reader')
        self.assertEqual(reader.book.title, 'Quick Note')

    def test_pasting_markdown_auto_switches_to_preview_and_highlights_table_row(self):
        reader = Reader()
        self.addCleanup(reader.close)
        reader.show_screen('paste')
        md = (
            '## Remote Standards\n\n'
            'Every bullet point under **Experience** and **Projects** should follow '
            'Google\'s **XYZ structure**: *Accomplished [X], as measured by [Y], by doing [Z].* '
            'Never invent fake metrics.\n\n'
            '| Element | Bad | Good |\n'
            '| --- | --- | --- |\n'
            '| **Length** | 3 pages | **1 page** |\n'
        )
        reader.paste_view.editor.setPlainText(md)
        reader.paste_view._on_pasted()
        self.assertEqual(reader.paste_view._view_mode, 'preview')
        self.assertEqual(reader.paste_view.mode_stack.currentWidget(), reader.paste_view.preview)

        # Long sentence with bold + brackets highlights the ENTIRE sentence (>120 chars),
        # with no active dark-green QTextCursor selection masking the amber highlight.
        s_start = md.index('Every bullet point')
        s_end = md.index('[Z].*') + len('[Z].*')
        spoken = ("Every bullet point under Experience and Projects should follow "
                  "Google's XYZ structure: Accomplished X, as measured by Y, by doing Z.")
        reader.heard(Passage(-1, s_start, s_end, spoken))
        sels = reader.paste_view.preview.extraSelections()
        self.assertEqual(len(sels), 1)
        highlighted = sels[0].cursor.selectedText()
        self.assertIn('Every bullet point under Experience', highlighted)
        self.assertIn('by doing [Z].', highlighted)
        self.assertGreater(len(highlighted), 120)
        self.assertFalse(reader.paste_view.preview.textCursor().hasSelection())

        row_start = md.index('| **Length**')
        row_end = md.index('**1 page** |') + len('**1 page** |')
        reader.heard(Passage(-1, row_start, row_end, 'Length. Bad: 3 pages. Good: 1 page.'))
        # Every cell in the 3-column table row is highlighted in MD Preview.
        self.assertEqual(len(reader.paste_view.preview.extraSelections()), 3)

        # Read aloud menu actions on Paste & Listen stay on Paste & Listen (never jump to Reader)
        # and the Reader-only Resume button stays hidden on Paste & Listen.
        reader.resume = (0, 0)
        reader._update_chrome_visibility()
        self.assertTrue(reader.resume_btn.isHidden())
        reader._sync_read_menu()
        self.assertEqual(reader.read_all_action.text(), 'Read pasted text from start')
        with patch.object(reader.player, 'start_segments') as play_segs, \
             patch.object(reader, 'read_book') as read_book:
            reader._read_all_current()
            reader._read_here_current()
        self.assertEqual(reader.active_screen, 'paste')
        self.assertEqual(play_segs.call_count, 2)
        read_book.assert_not_called()

    def test_settings_theme_toggle_and_memory_reclamation(self):
        reader = Reader()
        self.addCleanup(reader.close)
        reader.show_screen('settings')
        reader.toggle_theme()
        self.assertEqual(reader.theme, 'dark')
        reader.settings_view.night_pages.setChecked(True)
        self.assertTrue(reader.pages.night_pages)
        reader.free_cached_memory()
        self.assertEqual(len(reader.pages.cache), 0)
        reclaim_memory()


if __name__ == '__main__':
    unittest.main()
