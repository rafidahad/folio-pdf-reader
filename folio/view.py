from bisect import bisect_right
from collections import OrderedDict

import pymupdf as pdf
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QMenu


class Pages(QGraphicsView):
    pageChanged = Signal(int)
    selected = Signal(bool)
    browse = Signal()
    playSelection = Signal()
    readHere = Signal(int, int)
    needsText = Signal(int)
    zoomChanged = Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(self.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setBackgroundBrush(QColor('#e7e9e5'))
        self.setCursor(Qt.IBeamCursor)
        self.book = None
        self.factor = None
        self.rects, self.tops = [], []
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.max_pages = 5
        self.max_cache_bytes = 96 * 1024 * 1024
        self.max_scale = 2.5
        self.dark = False
        self.night_pages = False
        self.canvas_color = QColor('#e7e9e5')
        self.shadow_color = QColor('#cbd0ca')
        self.spoken_color = QColor(240, 177, 62, 110)
        self.select_color = QColor(48, 153, 139, 90)
        self.anchor = self.tip = self.spoken = None
        self.dragging = False
        self.page_number = 0
        self.pending_view = None
        self.verticalScrollBar().sliderPressed.connect(self.browse)

    def set_theme(self, dark, night_pages=False):
        changed = (bool(dark) != self.dark) or (bool(night_pages) != self.night_pages)
        self.dark = bool(dark)
        self.night_pages = bool(night_pages)
        if self.dark:
            self.canvas_color = QColor('#151a18')
            self.shadow_color = QColor('#0b0e0d')
            self.spoken_color = QColor(245, 179, 73, 125)
            self.select_color = QColor(68, 184, 156, 100)
        else:
            self.canvas_color = QColor('#e7e9e5')
            self.shadow_color = QColor('#cbd0ca')
            self.spoken_color = QColor(240, 177, 62, 110)
            self.select_color = QColor(48, 153, 139, 90)
        self.setBackgroundBrush(self.canvas_color)
        if changed:
            self.clear_cache()
            self.viewport().update()

    def set_memory_mode(self, low_ram):
        self.max_pages = 3 if low_ram else 5
        self.max_cache_bytes = (48 if low_ram else 96) * 1024 * 1024
        self.max_scale = 2.0 if low_ram else 2.5
        self._evict_cache()

    def clear_cache(self):
        self.cache.clear()
        self.cache_bytes = 0

    def _evict_cache(self):
        while len(self.cache) > self.max_pages or (self.cache_bytes > self.max_cache_bytes and len(self.cache) > 1):
            _, (_, size) = self.cache.popitem(last=False)
            self.cache_bytes -= size

    def load(self, book, position=(0, 0.0)):
        self.book = book
        self.sizes = [book.doc[n].rect for n in range(len(book.doc))]
        self.clear_cache()
        self.anchor = self.tip = self.spoken = None
        self.page_number = 0
        self.arrange()
        self.pending_view = position if not self.isVisible() else None
        self.restore_position(position)
        self.pageChanged.emit(self.page_number)
        self.selected.emit(False)

    def arrange(self):
        if not self.book:
            return
        width = max(r.width for r in self.sizes)
        self.scale_factor = self.factor or max(.2, min(1.35, (self.viewport().width()-64) / width))
        s = self.scale_factor
        w = max(self.viewport().width()-2, width*s+48)
        self.rects, self.tops = [], []
        y = 24
        for size in self.sizes:
            self.tops.append(y)
            self.rects.append(QRectF((w-size.width*s)/2, y, size.width*s, size.height*s))
            y += size.height*s + 22
        self.setSceneRect(0, 0, w, y)
        self.clear_cache()
        self.viewport().update()
        self.zoomChanged.emit('Fit width' if self.factor is None else f'{s:.0%}')

    def resizeEvent(self, event):
        position = self.position()
        super().resizeEvent(event)
        self.arrange()
        if position is not None:
            self.restore_position(position)

    def showEvent(self, event):
        super().showEvent(event)
        if self.pending_view is not None:
            self.restore_position(self.pending_view)
            self.pending_view = None

    def position(self):
        if self.pending_view is not None:
            return self.pending_view
        if self.rects:
            y = self.mapToScene(0, 0).y() + 16
            page = self.page_at(y)
            rect = self.rects[page]
            return page, max(0.0, min(1.0, (y - rect.top()) / rect.height()))

    def visible_passage(self):
        if self.pending_view is not None and self.rects:
            page, fraction = self.pending_view
            rect = self.rects[page]
            top_y = rect.top() + fraction * rect.height() - 16
            visible = QRectF(0, top_y, max(self.sceneRect().width(), 800), max(self.viewport().height(), 600))
        else:
            page = self.page_number
            visible = self.mapToScene(self.viewport().rect()).boundingRect()
        layout = self.book.layout(page)
        for start, _, bounds, _ in layout.lines:
            if self.mapped(page, pdf.Rect(bounds)).intersects(visible):
                for passage in layout.passages(page):
                    if passage.end > start:
                        return page, passage.start
        return page, 0

    def restore_position(self, position):
        page, fraction = position
        rect = self.rects[page]
        self.verticalScrollBar().setValue(round(rect.top() + fraction * rect.height() - 16))
        self.update_page()

    def zoom(self, step):
        if not self.rects:
            return
        page = self.page_number
        self.factor = None if step == 0 else max(.35, min(2.5, self.scale_factor+step))
        self.arrange()
        self.jump(page)

    def jump(self, page):
        if 0 <= page < len(self.rects):
            self.verticalScrollBar().setValue(round(self.rects[page].top()-16))
            self.update_page()

    def page_at(self, y):
        return max(0, min(len(self.tops)-1, bisect_right(self.tops, y)-1))

    def update_page(self):
        if self.rects:
            top = self.mapToScene(0, 0).y()
            current = self.page_at(top + min(100, self.viewport().height()/3))
            if current != self.page_number:
                self.page_number = current
                self.pageChanged.emit(current)

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.update_page()

    def wheelEvent(self, event):
        self.browse.emit()
        if event.modifiers() & Qt.ControlModifier:
            self.zoom(.15 if event.angleDelta().y() > 0 else -.15)
        else:
            super().wheelEvent(event)

    def bitmap(self, page):
        if page in self.cache:
            self.cache.move_to_end(page)
            return self.cache[page][0]
        scale = min(self.max_scale, max(1, self.scale_factor * self.devicePixelRatioF()))
        pix = self.book.doc[page].get_pixmap(matrix=pdf.Matrix(scale, scale),
                                             colorspace=pdf.csRGB, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
        if self.dark and self.night_pages:
            img = img.copy()
            img.invertPixels(QImage.InvertRgb)
        bitmap = QPixmap.fromImage(img)
        byte_size = pix.width * pix.height * 4
        self.cache[page] = (bitmap, byte_size)
        self.cache_bytes += byte_size
        self._evict_cache()
        return bitmap

    def drawBackground(self, painter, exposed):
        painter.fillRect(exposed, self.canvas_color)
        if not self.rects:
            return
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for page in range(self.page_at(exposed.top()), self.page_at(exposed.bottom())+1):
            rect = self.rects[page]
            if not rect.intersects(exposed):
                continue
            painter.fillRect(rect.translated(1, 2), self.shadow_color)
            pix = self.bitmap(page)
            painter.drawPixmap(rect, pix, QRectF(pix.rect()))
            if self.spoken and self.spoken.page == page:
                self.tint(painter, page, self.spoken.start, self.spoken.end, self.spoken_color)
            span = self.selection()
            if span and span[0][0] <= page <= span[1][0]:
                a, b = span
                lay = self.book.layout(page)
                self.tint(painter, page, a[1] if page == a[0] else 0,
                          b[1] if page == b[0] else len(lay.text), self.select_color)

    def mapped(self, page, rect):
        origin, s = self.rects[page], self.scale_factor
        return QRectF(origin.x()+rect.x0*s, origin.y()+rect.y0*s, rect.width*s, rect.height*s)

    def tint(self, painter, page, a, b, color):
        for box in self.book.layout(page).rectangles(a, b):
            painter.fillRect(self.mapped(page, box), color)

    def highlight(self, passage, follow):
        self.spoken = passage
        if passage and follow:
            first = next(self.book.layout(passage.page).rectangles(passage.start, passage.end), None)
            if first:
                self.ensureVisible(self.mapped(passage.page, first), 12, 45)
        self.viewport().update()

    def locate(self, pos, clamp=False):
        if not self.rects:
            return None
        p = self.mapToScene(pos)
        page = self.page_at(p.y())
        rect = self.rects[page]
        if not clamp and not rect.contains(p):
            return None
        layout = self.book.layout(page)
        if not layout.lines:
            self.needsText.emit(page)
            return None
        local = (p-rect.topLeft()) / self.scale_factor
        offset = layout.offset_at(local.x(), local.y())
        return page, offset

    def selection(self):
        if self.anchor is not None and self.tip is not None and self.anchor != self.tip:
            return sorted((self.anchor, self.tip))
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.anchor = self.tip = self.locate(event.position().toPoint())
            self.dragging = self.anchor is not None
            self.selected.emit(False)
            self.viewport().update()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging:
            pos = event.position().toPoint()
            if pos.y() < 20 or pos.y() > self.viewport().height()-20:
                self.verticalScrollBar().setValue(self.verticalScrollBar().value() +
                                                   (-22 if pos.y() < 20 else 22))
            self.tip = self.locate(pos, True) or self.tip
            self.viewport().update()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.dragging:
            self.tip = self.locate(event.position().toPoint(), True) or self.tip
            self.dragging = False
            self.selected.emit(bool(self.selection()))
            self.viewport().update()
        else:
            super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        hit = self.locate(event.pos())
        menu = QMenu(self)
        if self.selection():
            menu.addAction('Play selection', self.playSelection.emit)
        if hit:
            page, pos = hit
            text = self.book.layout(page).text
            while pos > 0 and pos < len(text) and text[pos-1].isalnum() and text[pos].isalnum():
                pos -= 1
            menu.addAction('Read from here', lambda: self.readHere.emit(page, pos))
        if menu.actions():
            menu.exec(event.globalPos())
