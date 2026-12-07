"""Every row of a dropdown must be readable, whatever colours the combobox itself has."""
from collections import Counter
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
if sys.platform == 'win32':  # the offscreen plugin has no fonts of its own on Windows
    os.environ.setdefault('QT_QPA_FONTDIR', str(Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'))

from PySide6.QtCore import QPoint, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from folio.app import Reader  # noqa: E402


def contrast(a, b):
    """WCAG contrast ratio between two 0xRRGGBB colours."""
    def luminance(value):
        channels = [((value >> shift) & 255) / 255 for shift in (16, 8, 0)]
        linear = [value / 12.92 if value <= .03928 else ((value + .055) / 1.055) ** 2.4 for value in channels]
        return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


class DropdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def painted(self, combo):
        """(background, text) colours of every row of the open dropdown, as painted."""
        combo.showPopup()
        for _ in range(3):
            self.app.processEvents()
        view = combo.view()
        image = view.window().grab().toImage()
        combo.hidePopup()
        ratio = image.devicePixelRatio()
        top = view.viewport().mapTo(view.window(), QPoint(0, 0)).y()
        step = view.visualRect(combo.model().index(0, 0)).height()
        rows = []
        for row in range(combo.count()):
            pixels = [image.pixel(x, y) & 0xffffff
                      for y in range(round((top + row * step) * ratio) + 2, round((top + (row + 1) * step) * ratio) - 2)
                      for x in range(4, image.width() - 4)]
            background = Counter(pixels).most_common(1)[0][0]
            # Glyphs are thin, so their most contrasting pixel stands in for the text colour.
            rows.append((background, max(pixels, key=lambda value: contrast(value, background))))
        return rows

    def test_every_row_is_readable_and_the_current_one_stands_out(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = patch('folio.app.QSettings', side_effect=lambda *_: QSettings(
            str(Path(tmp.name) / 'state.ini'), QSettings.IniFormat))
        settings.start()
        self.addCleanup(settings.stop)
        offline = QSettings(str(Path(tmp.name) / 'state.ini'), QSettings.IniFormat)
        offline.setValue('checkUpdates', False)  # the test does not ask the network for releases
        offline.sync()
        reader = Reader(None)
        self.addCleanup(reader.close)
        reader.show_screen('reader')
        reader.show()
        for theme in ('light', 'dark'):
            reader.theme_setting = theme
            reader.apply_theme()
            self.app.processEvents()
            for name in ('voices', 'speed'):
                combo = getattr(reader, name)
                rows = self.painted(combo)
                for row, (background, text) in enumerate(rows):
                    with self.subTest(theme=theme, row=f'{name}: {combo.itemText(row)}'):
                        self.assertGreaterEqual(contrast(text, background), 3, f'#{text:06x} on #{background:06x}')
                current = combo.currentIndex()
                others = [rows[row][0] for row in range(combo.count()) if row != current]
                with self.subTest(theme=theme, row=f'{name}: the current row stands out'):
                    for other in others:
                        self.assertGreaterEqual(contrast(rows[current][0], other), 1.5,
                                                f'#{rows[current][0]:06x} among #{other:06x}')


if __name__ == '__main__':
    unittest.main()
