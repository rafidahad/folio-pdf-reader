from concurrent.futures import ProcessPoolExecutor
from datetime import date
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import shutil
import threading
from tempfile import TemporaryDirectory

from PySide6.QtCore import QProcess, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMessageBox, QProgressDialog, QPushButton, QSlider, QSpinBox,
    QVBoxLayout, QWidget,
)

from . import __version__
from .book import Book, Layout, PasswordRequired, recognize
from .player import Playback
from .runtime import ICON, ROOT, in_flatpak, worker_command
from .style import CSS, follow_list_palette, icon
from .update import build, latest_release, newer, notes
from .view import Pages
from .voice import BUILTIN_VOICES, DEFAULT_VOICE, PIPER_VOICE

GUIDE = ROOT / 'output/pdf/Reading by ear.pdf'


def label(text, name=''):
    item = QLabel(text)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    return item


def panel(name, vertical=False, margins=(0,0,0,0), gap=8):
    widget = QFrame()
    widget.setObjectName(name)
    layout = (QVBoxLayout if vertical else QHBoxLayout)(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    return widget, layout


def button(text, slot, name='', glyph=None, hint=None):
    item = QPushButton(text)
    item.setObjectName(name)
    if glyph:
        item.setIcon(icon(glyph, '#fbf9ed' if name in ('primary','transportPlay','selection') else '#294637'))
    item.clicked.connect(lambda checked=False: slot())
    if hint:
        item.setToolTip(hint)
        item.setAccessibleName(hint)
    return item


def release_prompt(parent, tag, page, checking):
    """What to do about a newer release. The answer is the button that was clicked."""
    box = QMessageBox(QMessageBox.Information, 'Update available',
                      f'Folio {tag.removeprefix("v")} is available. This is Folio {__version__}.', parent=parent)
    box.setInformativeText(f'Get the new version from {page}')
    box.opened = box.addButton('Open the releases page', QMessageBox.AcceptRole)
    box.skipped = box.addButton('Skip this version', QMessageBox.ActionRole)
    box.addButton('Remind me tomorrow', QMessageBox.RejectRole)
    # PySide leaves a checkbox made here owned by Python, so the box must hold on to it as well.
    box.check = QCheckBox('Check for updates when Folio starts')
    box.setCheckBox(box.check)
    box.check.setChecked(checking)
    return box


class Reader(QMainWindow):
    release_checked = Signal(object)

    def __init__(self, path=None):
        super().__init__()
        self.settings = QSettings('FolioReader', 'Folio')
        self.book = self.resume = self.export_job = None
        self.ocr_pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'))
        self.scans = {}
        self.player = Playback(self, self.get_layout)
        self.scan_timer = QTimer(self, interval=120)
        self.scan_timer.timeout.connect(self.check_scans)
        self.setWindowTitle('Folio')
        app_icon = QIcon(str(ICON))
        QApplication.setWindowIcon(app_icon)
        self.setWindowIcon(app_icon)
        self.resize(1160, 820)
        self.setMinimumSize(830, 520)
        self.setAcceptDrops(True)
        root, outer = panel('root', True, gap=0)
        self.setCentralWidget(root)

        header, h = panel('header', margins=(22,10,22,10), gap=12)
        mark = label('')
        mark.setFixedSize(37,37)
        mark.setAlignment(Qt.AlignCenter)
        mark.setPixmap(app_icon.pixmap(37,37))
        h.addWidget(mark)
        h.addWidget(label('Folio','brand'))
        h.addSpacing(4)
        h.addWidget(label('PDF audio reader','descriptor'))
        h.addStretch()
        h.addWidget(button('Open PDF', self.open_dialog, 'primary', 'open'))
        h.addWidget(button('Export audio', self.export_audio, glyph='export'))
        outer.addWidget(header)

        body, row = panel('body', gap=0)
        outer.addWidget(body,1)
        side, column = panel('sidebar', True, (17,25,17,18), 10)
        side.setFixedWidth(226)
        row.addWidget(side)
        column.addWidget(label('DOCUMENT','caption'))
        self.title = label('', 'booktitle')
        self.title.setWordWrap(True)
        column.addWidget(self.title)
        self.details = label('', 'muted')
        column.addWidget(self.details)
        column.addSpacing(10)
        column.addWidget(label('','rule'))
        column.addSpacing(10)
        column.addWidget(label('CONTENTS','caption'))
        self.outline = QListWidget()
        self.outline.setAccessibleName('Document contents')
        self.outline.itemClicked.connect(lambda item: self.browse_page(item.data(Qt.UserRole)))
        self.outline.itemActivated.connect(lambda item: self.browse_page(item.data(Qt.UserRole)))
        column.addWidget(self.outline,1)
        column.addWidget(label('','rule'))
        column.addSpacing(8)
        column.addWidget(label('NARRATION VOICE','caption'))
        self.voices = QComboBox()
        self.voices.setAccessibleName('Local narration voice')
        for voice_id, name in BUILTIN_VOICES.items():
            self.voices.addItem(name, voice_id)
        for path_ in self.settings.value('extraVoices', [], type=list):
            if path_ not in BUILTIN_VOICES and Path(path_).is_file():
                self.voices.addItem(Path(path_).stem, path_)
        self.voices.addItem('Import voice…', None)
        # Move the former bundled default to Heart once while keeping imported voices.
        legacy = self.settings.value('voice', DEFAULT_VOICE)
        preferred = DEFAULT_VOICE if legacy == str(PIPER_VOICE) else legacy
        self.saved_voice = self.settings.value('narrationVoice', preferred)
        chosen = self.voices.findData(self.saved_voice)
        self.voices.setCurrentIndex(max(0, chosen))
        self.voices.activated.connect(self.voice_selected)
        follow_list_palette(self.voices)
        column.addWidget(self.voices)
        column.addWidget(label('Runs on this device','muted'))

        center, stack = panel('center',True,gap=0)
        row.addWidget(center,1)
        bar, tools = panel('bar', margins=(13,7,14,7))
        tools.addWidget(label('Page'))
        self.number = QSpinBox()
        self.number.setAccessibleName('Go to page')
        self.number.setKeyboardTracking(False)
        self.number.valueChanged.connect(lambda n: self.browse_page(n-1))
        tools.addWidget(self.number)
        self.page_total = label('', 'count')
        tools.addWidget(self.page_total)
        tools.addStretch()
        tools.addWidget(button('−', lambda: self.pages.zoom(-.15), 'flat', hint='Zoom out'))
        self.zoom_label = button('Fit width', lambda: self.pages.zoom(0), 'flat', hint='Fit to width')
        tools.addWidget(self.zoom_label)
        tools.addWidget(button('+', lambda: self.pages.zoom(.15), 'flat', hint='Zoom in'))
        stack.addWidget(bar)
        self.pages = Pages()
        stack.addWidget(self.pages,1)
        self.view_timer = QTimer(self, interval=400, singleShot=True)
        self.view_timer.timeout.connect(self.save_view)
        self.pages.verticalScrollBar().valueChanged.connect(lambda _: self.view_timer.start())
        self.selection_btn = button('Play selection',self.play_selection,'selection','play')
        self.selection_btn.setParent(self.pages.viewport())
        self.selection_btn.hide()
        self.pages.selected.connect(self.selection_changed)
        self.pages.playSelection.connect(self.play_selection)
        self.pages.readHere.connect(lambda p,i: self.read_book((p,i)))
        self.pages.needsText.connect(self.get_layout)
        self.pages.browse.connect(self.manual_browse)
        self.pages.pageChanged.connect(self.page_changed)
        self.pages.zoomChanged.connect(self.zoom_label.setText)

        transport, controls = panel('transport',margins=(18,11,18,11),gap=8)
        outer.addWidget(transport)
        controls.addWidget(button('',lambda: self.skip(-1),'flat','prev','Previous sentence'))
        self.play = button('', self.toggle, 'transportPlay', 'play', 'Play or pause (Space)')
        controls.addWidget(self.play)
        controls.addWidget(button('',lambda: self.skip(1),'flat','next','Next sentence'))
        controls.addSpacing(6)
        self.actions = QPushButton('Read aloud')
        menu = QMenu(self)
        menu.addAction('Read whole PDF', lambda: self.read_book((0,0)))
        menu.addAction('Read from this page', lambda: self.read_book((self.pages.page_number,0)))
        self.selection_action = menu.addAction('Play selection',self.play_selection)
        menu.addAction('Stop', self.player.stop)
        self.actions.setMenu(menu)
        controls.addWidget(self.actions)
        self.resume_btn = button('Resume book', self.continue_book)
        controls.addWidget(self.resume_btn)
        self.resume_btn.hide()
        self.status = label('Ready', 'secondary')
        self.status.setMinimumWidth(35)
        self.status.setWordWrap(True)
        controls.addWidget(self.status,1)
        self.follow = QCheckBox('Follow text')
        self.follow.setChecked(True)
        self.follow.clicked.connect(lambda yes: self.pages.highlight(self.player.current, yes))
        controls.addWidget(self.follow)
        self.speed = QComboBox()
        self.speed.setAccessibleName('Narration speed')
        for rate in (.75,1.,1.25,1.5,1.75,2.):
            self.speed.addItem(f'{rate:g}×',rate)
        self.speed.setCurrentIndex(max(0,self.speed.findData(self.settings.value('speed',1.,type=float))))
        follow_list_palette(self.speed)
        self.speed.activated.connect(self.settings_changed)
        controls.addWidget(self.speed)
        speaker = label('')
        speaker.setPixmap(icon('sound').pixmap(18,18))
        controls.addWidget(speaker)
        volume = QSlider(Qt.Horizontal)
        volume.setAccessibleName('Volume')
        volume.setFixedWidth(65)
        volume.setRange(0,100)
        volume.setValue(self.settings.value('volume',85,type=int))
        self.player.set_volume(volume.value()/100)
        volume.valueChanged.connect(lambda v: (self.player.set_volume(v/100),self.settings.setValue('volume',v)))
        controls.addWidget(volume)
        self.player.changed.connect(self.player_state)
        self.player.heard.connect(self.heard)
        self.player.checkpoint.connect(self.save_audio)
        self.player.finished.connect(self.completed)
        self.player.failed.connect(self.issue)
        for key, fn in [('Ctrl+O', self.open_dialog),('Space',self.toggle),
                        ('Ctrl+Return',self.play_selection),('Esc',self.player.stop)]:
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(fn)
        self.setStyleSheet(CSS)
        last = self.settings.value('lastDocument', '', type=str)
        if path:
            self.open_book(path)
        if not self.book and last and Path(last).is_file() and str(path) != last:
            self.open_book(last)
        if not self.book:
            self.open_book(GUIDE, remember=False)
        self.release_checked.connect(self.release_found)
        self.announce_build()
        self.check_for_release()

    def announce_build(self):
        """Say what changed once the files in use have been replaced by a newer build."""
        current, description = build()
        known = self.settings.value('knownBuild', '', type=str)
        self.settings.setValue('knownBuild', current)
        if known and known != current:
            QMessageBox.information(self, 'Folio was updated', f'{description}\n\n{notes()}')

    def check_for_release(self):
        """Ask the project's releases, at most once a day, whether a newer version exists."""
        if (in_flatpak()
                or not self.settings.value('checkUpdates', True, type=bool)
                or self.settings.value('releaseChecked') == date.today().isoformat()):
            return
        threading.Thread(target=self.fetch_release, daemon=True).start()

    def fetch_release(self):
        try:
            release = latest_release()
        except (OSError, ValueError, KeyError):  # offline, rate-limited, or nothing published yet
            release = None
        self.release_checked.emit(release)

    def release_found(self, release):
        if not release:
            return  # nothing was learned, so ask again next time Folio starts
        tag, page = release
        self.settings.setValue('releaseChecked', date.today().isoformat())
        checking = self.settings.value('checkUpdates', True, type=bool)
        if newer(tag) and tag != self.settings.value('skippedRelease', '', type=str):
            prompt = release_prompt(self, tag, page, checking)
            prompt.exec()
            if prompt.checkBox().isChecked() != checking:
                self.settings.setValue('checkUpdates', prompt.checkBox().isChecked())
            if prompt.clickedButton() is prompt.opened:
                QDesktopServices.openUrl(QUrl(page))
            elif prompt.clickedButton() is prompt.skipped:
                self.settings.setValue('skippedRelease', tag)

    def issue(self, message):
        self.status.setText('Needs attention')
        QMessageBox.warning(self, 'Folio', message)

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self,'Open PDF','','PDF documents (*.pdf *.PDF)')
        if path:
            self.open_book(path)

    def open_book(self, path, remember=True):
        password = ''
        while True:
            try:
                book = Book(path,password)
                break
            except PasswordRequired:
                password, ok = QInputDialog.getText(self,'Unlock PDF','Document password',QLineEdit.Password)
                if not ok:
                    return
            except Exception as exc:
                self.issue(str(exc))
                return
        self.save_view()
        self.player.stop()
        for future in self.scans.values():
            future.cancel()
        self.scans.clear()
        if self.book:
            self.book.close()
        self.book = book
        stat = book.path.stat()
        self.key = 'positions/'+sha256(f'{book.path}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
        saved = self.settings.value(self.key, {})
        # Version 0.1.0 stored only "page,character" at the start of a sentence.
        if isinstance(saved, str):
            parts = saved.split(',')
            saved = dict(zip(('page', 'start'), parts)) if len(parts) == 2 else {}
        self.audio_mark = saved if isinstance(saved, dict) else {}
        self.finished_book = bool(self.audio_mark.get('finished'))
        self.resume = None
        try:
            page, start = int(self.audio_mark['page']), int(self.audio_mark['start'])
            if 0 <= page < len(book.doc) and start >= 0:
                self.resume = (page, start)
        except (KeyError, TypeError, ValueError):
            pass
        self.resume_btn.setVisible(self.resume is not None)
        if self.resume:
            self.resume_btn.setToolTip(f'Continue listening on page {self.resume[0]+1}')
        view = self.settings.value(self.key + '/view', [])
        position = (self.resume[0] if self.resume else 0, 0.0)
        try:
            page, fraction = int(view[0]), float(view[1])
            if 0 <= page < len(book.doc) and 0 <= fraction <= 1:
                position = (page, fraction)
        except (IndexError, KeyError, TypeError, ValueError):
            pass
        self.title.setText(book.title)
        self.title.setToolTip(str(book.path))
        self.details.setText(f'{len(book.doc)} pages')
        self.setWindowTitle(f'{book.title} · Folio')
        self.page_total.setText(f'of {len(book.doc)}')
        self.number.blockSignals(True)
        self.number.setRange(1,len(book.doc))
        self.number.blockSignals(False)
        self.outline.clear()
        for title, page in book.toc or [(f'Page {n+1}', n) for n in range(len(book.doc))]:
            item = QListWidgetItem(title)
            item.setToolTip(f'{title} · Page {page+1}')
            item.setData(Qt.UserRole,page)
            self.outline.addItem(item)
        self.pages.load(book, position)
        if remember:
            self.settings.setValue('lastDocument', str(book.path))
        self.follow.setChecked(True)
        if not self.scans:
            self.status.setText('Finished reading' if self.finished_book else 'Ready to read')

    def save_view(self):
        self.view_timer.stop()
        if self.book:
            position = self.pages.position()
            if position is not None:
                self.settings.setValue(self.key + '/view', list(position))

    def page_changed(self, page):
        self.number.blockSignals(True)
        self.number.setValue(page+1)
        self.number.blockSignals(False)
        active = 0
        for i in range(self.outline.count()):
            if self.outline.item(i).data(Qt.UserRole) <= page:
                active = i
        self.outline.setCurrentRow(active)
        self.get_layout(page)

    def manual_browse(self):
        if self.player.state != 'idle':
            self.follow.setChecked(False)

    def browse_page(self, page):
        self.manual_browse()
        self.pages.jump(page)

    def get_layout(self, page):
        layout = self.book.layout(page)
        if layout.text.strip() or page in self.book.ocr:
            return layout
        if page not in self.scans:
            self.status.setText(f'Recognizing page {page+1}…')
            self.scans[page] = self.ocr_pool.submit(recognize, self.book.path,self.book.password,page)
            self.scan_timer.start()
        return None

    def check_scans(self):
        for page, future in list(self.scans.items()):
            if not future.done():
                continue
            del self.scans[page]
            try:
                layout = future.result()
                self.status.setText('Text ready' if layout.lines else f'No text on page {page+1}')
            except Exception as exc:
                layout = Layout('', [], [])
                self.status.setText(f'OCR unavailable on page {page+1}')
                self.status.setToolTip(str(exc))
            self.book.ocr[page] = layout
            self.pages.viewport().update()
        if not self.scans:
            self.scan_timer.stop()

    def selection_changed(self, selected):
        self.selection_action.setEnabled(selected)
        self.selection_btn.setVisible(selected)
        if selected:
            self.selection_btn.adjustSize()
            self.selection_btn.move(max(8,(self.pages.viewport().width()-self.selection_btn.width())//2),
                                    self.pages.viewport().height()-self.selection_btn.height()-14)
            self.selection_btn.raise_()

    def start(self, mode, start, end, elapsed_ms=0):
        self.follow.setChecked(True)
        self.player.start(mode,start,end,self.voices.currentData(),self.speed.currentData(),elapsed_ms)

    def continue_book(self):
        if not self.resume:
            start = (0, 0) if self.finished_book else self.pages.visible_passage()
            self.read_book(start)
            return
        elapsed = 0
        if (self.audio_mark.get('voice') == self.voices.currentData()
                and self.audio_mark.get('speed') == self.speed.currentData()):
            value = self.audio_mark.get('elapsed_ms', 0)
            if isinstance(value, int) and value > 0:
                elapsed = value
        self.read_book(self.resume, elapsed)

    def read_book(self, start, elapsed_ms=0):
        if self.book:
            self.resume_btn.hide()
            self.start('book', start, (len(self.book.doc)-1, None), elapsed_ms)

    def play_selection(self):
        span = self.pages.selection()
        if span:
            self.resume_btn.setVisible(self.resume is not None)
            self.start('selection', span[0], span[1])

    def toggle(self):
        if self.player.state != 'idle':
            self.player.toggle()
        elif self.pages.selection():
            self.play_selection()
        elif self.book:
            self.continue_book()

    def player_state(self, state):
        self.play.setIcon(icon('pause' if state in ('playing','preparing') else 'play','#fff8e6'))
        self.status.setText({'idle':'Ready to read','preparing':'Preparing voice…','playing':'Reading aloud',
                             'paused':'Paused'}[state])
        if state == 'idle':
            self.pages.highlight(None,False)

    def heard(self, passage):
        self.pages.highlight(passage,self.follow.isChecked())
        self.status.setText(f'Reading page {passage.page+1}')

    def save_audio(self, page, start, elapsed_ms):
        self.resume = (page, start)
        self.finished_book = False
        self.audio_mark = dict(page=page, start=start, elapsed_ms=elapsed_ms,
                               voice=self.player.voice, speed=self.player.speed)
        self.settings.setValue(self.key, self.audio_mark)
        self.resume_btn.setToolTip(f'Continue listening on page {page+1}')

    def completed(self, mode):
        self.status.setText('Finished reading')
        if mode == 'book':
            self.finished_book = True
            self.audio_mark = {'finished': True}
            self.settings.setValue(self.key, self.audio_mark)
            self.resume = None
            self.resume_btn.hide()

    def skip(self, direction):
        if not self.book:
            return
        player = self.player
        mode = player.mode or 'book'
        begin, end = (player.begin, player.end) if mode == 'selection' else ((0, 0), (len(self.book.doc)-1, None))
        current = player.current or (player.queue[0][0] if player.queue else None)
        page, offset = (current.page, current.start) if current else self.resume or (self.pages.page_number,0)
        target = begin
        if direction > 0:
            layout = self.get_layout(page)
            if layout is None:
                return
            limit = end[1] if page == end[0] else None
            passage = next(layout.passages(page,offset,limit),None)
            target = (page,passage.end if passage else offset)
        else:
            while page >= begin[0]:
                layout = self.get_layout(page)
                if layout is None:
                    return
                first = begin[1] if page == begin[0] else 0
                previous = [s for s in layout.passages(page,first) if offset is None or s.start < offset]
                if previous:
                    target = (page,previous[-1].start)
                    break
                page, offset = page-1, None
        self.start(mode,target,end)
        player.begin = begin

    def voice_selected(self):
        if self.voices.currentData() is None:
            path, _ = QFileDialog.getOpenFileName(self,'Import Piper voice','','Piper model (*.onnx)')
            old = self.saved_voice
            self.voices.setCurrentIndex(max(0,self.voices.findData(old)))
            if not path:
                return
            if not Path(path+'.json').is_file():
                self.issue('Place the matching .onnx.json configuration beside the voice model.')
                return
            idx = self.voices.findData(path)
            if idx < 0:
                idx = self.voices.count()-1
                self.voices.insertItem(idx,Path(path).stem,path)
            self.voices.setCurrentIndex(idx)
            self.settings.setValue('extraVoices',[self.voices.itemData(i) for i in range(len(BUILTIN_VOICES),self.voices.count()-1)])
        self.settings_changed()

    def settings_changed(self):
        self.saved_voice = self.voices.currentData()
        self.settings.setValue('narrationVoice',self.saved_voice)
        self.settings.setValue('speed',self.speed.currentData())
        player = self.player
        if player.state != 'idle':
            current = player.current or (player.queue[0][0] if player.queue else None)
            start = (current.page,current.start) if current else player.cursor
            paused = player.state == 'paused'
            self.start(player.mode,start,player.end)
            if paused and player.state != 'idle':
                player.toggle()

    def export_audio(self):
        if not self.book:
            return
        if self.export_job:
            self.progress.show()
            self.progress.raise_()
            return
        destination, _ = QFileDialog.getSaveFileName(self,'Export audiobook',
            str(self.book.path.with_suffix('.m4b')), 'M4B audiobook (*.m4b)')
        if not destination:
            return
        self.destination = Path(destination)
        if self.destination.suffix.lower() != '.m4b':
            self.destination = Path(destination+'.m4b')
            if self.destination.exists() and QMessageBox.question(self,'Replace audiobook?',
                    f'Replace {self.destination.name}?') != QMessageBox.Yes:
                return
        try:
            # On Windows the encoder can still hold the temporary audio file
            # briefly after a cancellation, so a failed cleanup is not fatal.
            try:
                self.export_temp = TemporaryDirectory(prefix='.folio-',dir=self.destination.parent,
                                                      ignore_cleanup_errors=True)
            except OSError:
                # Portal or read-only parent mounts may forbid sibling temp folders.
                self.export_temp = TemporaryDirectory(prefix='folio-',ignore_cleanup_errors=True)
        except OSError as exc:
            self.issue(str(exc))
            return
        self.progress = QProgressDialog('Preparing audiobook…','Cancel',0,len(self.book.doc),self)
        self.progress.setWindowTitle('Export audio')
        self.progress.setAutoClose(False)
        self.progress.setAutoReset(False)
        self.export_cancelled = False
        self.progress.canceled.connect(self.cancel_export)
        self.progress.show()
        job = self.export_job = QProcess(self)
        job.setWorkingDirectory(str(ROOT))
        job.readyReadStandardOutput.connect(self.export_progress)
        job.finished.connect(self.export_finished)
        job.start(*worker_command('folio.export'))
        if not job.waitForStarted(2000):
            self.export_finished(-1)
            return
        args = dict(path=str(self.book.path),password=self.book.password,voice=self.voices.currentData(),
                    speed=self.speed.currentData(),folder=self.export_temp.name)
        job.write((json.dumps(args)+'\n').encode())
        # stdin stays open: it is the cancel channel that cancel_export() speaks into.

    def export_progress(self):
        while self.export_job and self.export_job.canReadLine():
            page, count = map(int,bytes(self.export_job.readLine()).decode().strip().split('/'))
            self.progress.setLabelText(f'Narrating page {page} of {count}')
            self.progress.setValue(page-1)

    def cancel_export(self):
        if self.export_job:
            self.export_cancelled = True
            job = self.export_job
            job.write(b'stop\n')
            # The worker stops its encoder on request. A worker still inside a long
            # synthesis is then forced, by which time that encoder is already gone.
            QTimer.singleShot(3000,lambda: job.kill() if self.export_job is job else None)

    def export_finished(self, code, *_):
        job, self.export_job = self.export_job, None
        if not job:
            return
        self.progress.close()
        self.progress.deleteLater()
        try:
            if not self.export_cancelled:
                if code:
                    lines = bytes(job.readAllStandardError()).decode(errors='replace').strip().splitlines()
                    raise RuntimeError(lines[-1] if lines else 'The export process could not start.')
                built = Path(self.export_temp.name)/'book.m4b'
                try:
                    built.replace(self.destination)
                except OSError:
                    shutil.copyfile(built, self.destination)
                self.status.setText('Audiobook saved')
                self.status.setToolTip(str(self.destination))
        except Exception as exc:
            self.issue(str(exc))
        finally:
            self.export_temp.cleanup()
            job.deleteLater()

    def dragEnterEvent(self,event):
        if any(url.toLocalFile().lower().endswith('.pdf') for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        path = next((u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile().lower().endswith('.pdf')),None)
        if path:
            self.open_book(path)
            event.acceptProposedAction()

    def closeEvent(self,event):
        if self.export_job:
            if QMessageBox.question(self,'Export in progress','Cancel the audiobook export and quit?') != QMessageBox.Yes:
                event.ignore()
                return
            job = self.export_job
            self.cancel_export()
            if not job.waitForFinished(3000):
                # No event loop is left to finish the job, so do it here rather
                # than leave the export folder beside the user's audiobook.
                job.kill()
                job.waitForFinished(1000)
                self.export_job = None
            self.export_temp.cleanup()
        self.save_view()
        self.player.close()
        self.scan_timer.stop()
        self.ocr_pool.shutdown(wait=False,cancel_futures=True)
        if self.book:
            self.book.close()
        self.settings.sync()
        super().closeEvent(event)
