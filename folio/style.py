from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QStyleOptionViewItem, QStyledItemDelegate

GREEN = '#28483d'


def icon(name, color=GREEN, size=22):
    pix = QPixmap(size*2, size*2)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size/12, size/12)
    pen = QPen(QColor(color), 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    if name in ('play', 'next', 'prev'):
        if name == 'prev':
            p.translate(24, 0)
            p.scale(-1, 1)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(7,4), QPointF(20,12), QPointF(7,20)]))
        if name != 'play':
            p.drawRoundedRect(QRectF(20,4,2,16),1,1)
    elif name == 'pause':
        p.fillRect(QRectF(6,4,4,16), QColor(color))
        p.fillRect(QRectF(15,4,4,16), QColor(color))
    elif name == 'wave':
        for x,h in [(3,3),(7,6),(11,10),(15,7),(19,4),(23,2)]:
            p.drawLine(x,12-h,x,12+h)
    elif name == 'open':
        p.drawPolyline(QPolygonF([QPointF(3,19),QPointF(3,5),QPointF(9,5),QPointF(12,8),QPointF(20,8)]))
        p.drawPolygon(QPolygonF([QPointF(3,19),QPointF(6,10),QPointF(22,10),QPointF(19,19)]))
    elif name == 'export':
        p.drawLine(12,3,12,15)
        p.drawLine(8,11,12,15)
        p.drawLine(12,15,16,11)
        p.drawPolyline(QPolygonF([QPointF(4,16),QPointF(4,20),QPointF(20,20),QPointF(20,16)]))
    elif name == 'sound':
        p.drawPolygon(QPolygonF([QPointF(3,9),QPointF(7,9),QPointF(12,5),QPointF(12,19),QPointF(7,15),QPointF(3,15)]))
        p.drawArc(QRectF(9,6,10,12), -55*16,110*16)
        p.drawArc(QRectF(6,3,17,18), -50*16,100*16)
    elif name == 'book':
        p.drawRoundedRect(QRectF(5,3,14,18), 2,2)
        p.drawLine(9,3,9,21)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


class ListPalette(QStyledItemDelegate):
    """Paint the rows of a popup list in the list's own stylesheet colours.

    Qt paints the rows of a combobox popup with the combobox's colours instead, so
    the light text of a combobox on the dark sidebar would vanish on a light popup.
    """
    def __init__(self, view):
        super().__init__(view)
        self.sizer = view.itemDelegate()  # the combobox's own delegate keeps sizing the rows

    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        option.palette = self.parent().palette()
        super().paint(painter, option, index)

    def sizeHint(self, option, index):
        return self.sizer.sizeHint(option, index)


def follow_list_palette(combo):
    view = combo.view()
    view.setItemDelegate(ListPalette(view))


CSS = """
QWidget { color: #233c33; font-family: Lato, sans-serif; font-size: 14px; }
QMainWindow, #root { background: #fafaf6; }
#header, #transport { background: #fafaf6; }
#header { border-bottom: 1px solid #cdd3c9; }
#transport { border-top: 1px solid #b9c4b9; }
#brand { font-family: FreeSerif, serif; font-size: 35px; font-weight: bold; }
#mark { background: #ae5537; border-radius: 9px; }
#descriptor, #secondary, #count { color: #586b60; }
#sidebar { background: #223c32; }
#sidebar QLabel { color: #f4f4e8; }
#sidebar #caption { color: #b4c8b9; font-size: 11px; font-weight: bold; }
#sidebar #booktitle { font-family: FreeSerif, serif; font-size: 26px; }
#sidebar #muted { color: #c5d4c9; font-size: 12px; }
#sidebar QComboBox { background: #2f4b3d; color: #f3f5ee; border: 1px solid #60796a; }
#sidebar QComboBox QAbstractItemView { color: #213d32; background: #f5f7f1; }
QComboBox QAbstractItemView { color: #233c33; background: #fafbf6; selection-background-color: #3e5d4b; selection-color: #fff9e9; }
QListWidget { background: transparent; border: 0; outline: none; color: #dfebe0; }
QListWidget::item { padding: 9px 6px; border-radius: 5px; }
QListWidget::item:selected { color: #fff9e9; background: #3e5d4b; }
QListWidget::item:hover:!selected { background: #304a3c; }
#rule { background: #466453; max-height: 1px; min-height: 1px; }
#bar { background: #f0f2ec; border-bottom: 1px solid #cbd2c8; }
QPushButton, QComboBox, QSpinBox { border: 1px solid #c3cbbf; border-radius: 6px; background: #fafbf6; padding: 7px 11px; }
QPushButton:hover, QComboBox:hover { background: #e4ecdf; }
QPushButton:pressed { background: #cddbc9; }
QPushButton:disabled { color: #89968a; }
QPushButton#primary, QPushButton#transportPlay { color: #fffdf3; background: #2c4c3e; border: 0; }
QPushButton#primary:hover, QPushButton#transportPlay:hover { background: #43644f; }
QPushButton#transportPlay { border-radius: 22px; padding: 0; min-width: 44px; max-width: 44px; min-height: 44px; }
QPushButton#flat { background: transparent; border: 0; padding: 5px; }
QPushButton#flat:hover { background: #dfe7db; }
QPushButton#selection { color: #fff9ed; background: #9e492e; border: 0; padding: 10px 15px; }
QCheckBox { spacing: 6px; }
QSlider::groove:horizontal { height: 4px; background: #c6d0c4; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4a6751; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; background: #2c4c3e; border-radius: 6px; }
QScrollBar:vertical { width: 11px; background: #e4e9e1; }
QScrollBar::handle:vertical { min-height: 28px; border-radius: 4px; background: #b0bdad; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #fbfcf8; border: 1px solid #c1ccbf; padding: 4px; }
QMenu::item { padding: 7px 14px; }
QMenu::item:selected { background: #e1eadc; }
"""
