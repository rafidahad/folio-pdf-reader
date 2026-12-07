"""Render Folio's SVG mark into the multi-size Windows icon:
    .venv\\Scripts\\python scripts\\make_icon.py
"""
import os
import struct
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QBuffer, QIODevice, QSize  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MARK = ROOT / 'packaging/linux/io.github.rafidahad.Folio.svg'
ICON = ROOT / 'packaging/windows/Folio.ico'
SIZES = (16, 24, 32, 48, 64, 128, 256)


def main():
    app = QApplication([])  # noqa: F841 -- Qt needs an application before it can render
    mark = QIcon(str(MARK))
    frames = []
    for size in SIZES:
        pixmap = mark.pixmap(QSize(size, size))
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if pixmap.isNull() or not pixmap.save(buffer, 'PNG'):
            raise SystemExit(f'The mark could not be rendered at {size} pixels.')
        frames.append((size, bytes(buffer.data())))

    # An .ico is a directory of image entries followed by the images themselves.
    directory, images, offset = b'', b'', 6 + 16 * len(frames)
    for size, image in frames:
        directory += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        images += image
        offset += len(image)
    ICON.write_bytes(struct.pack('<HHH', 0, 1, len(frames)) + directory + images)
    print(f'Wrote {ICON} with {len(frames)} sizes.')


if __name__ == '__main__':
    main()
