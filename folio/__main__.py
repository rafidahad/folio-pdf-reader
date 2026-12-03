import os
import sys
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
from . import APP_ID, __version__
from .app import Reader


def main():
    if sys.platform.startswith('linux'):
        # Let the desktop provide its Files dialog, including GNOME's Nautilus picker.
        os.environ.setdefault('QT_QPA_PLATFORMTHEME', 'xdgdesktopportal')
    QCoreApplication.setApplicationName('Folio')
    QCoreApplication.setApplicationVersion(__version__)
    QGuiApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    app.setApplicationDisplayName('Folio')
    app.setStyle('Fusion')
    win = Reader(sys.argv[1] if len(sys.argv)>1 else None)
    win.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
