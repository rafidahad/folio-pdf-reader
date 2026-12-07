import os
import sys
from PySide6.QtCore import QCoreApplication, QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
from . import APP_ID, __version__
from .app import Reader
from .style import resolve_theme


def main():
    if sys.platform.startswith('linux'):
        # Let the desktop provide its Files dialog, including GNOME's Nautilus picker.
        os.environ.setdefault('QT_QPA_PLATFORMTHEME', 'xdgdesktopportal')
    QCoreApplication.setApplicationName('Folio')
    QCoreApplication.setApplicationVersion(__version__)
    QGuiApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    saved_theme = QSettings('FolioReader', 'Folio').value('theme', 'light', type=str)
    scheme = Qt.ColorScheme.Dark if resolve_theme(saved_theme, app) == 'dark' else Qt.ColorScheme.Light
    app.styleHints().setColorScheme(scheme)
    app.setApplicationDisplayName('Folio')
    app.setStyle('Fusion')
    win = Reader(sys.argv[1] if len(sys.argv)>1 else None)
    win.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
