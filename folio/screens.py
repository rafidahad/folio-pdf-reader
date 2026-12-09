"""Modern screens for Folio: Welcome onboarding, Home dashboard, Paste & Listen, and Settings."""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
    QSlider, QStackedWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
)

from .documents import (
    ChatSegment, format_badge, looks_like_markdown, markdown_preview_html,
    parse_paste_segments,
)
from .bangla import bangla_vits_available
from .runtime import in_flatpak, model_dir, process_rss_mb
from .style import follow_list_palette, icon, palette_for
from .voice import BUILTIN_VOICES, detect_compute_device

SPEED_OPTIONS = (0.75, 1.0, 1.25, 1.5, 1.75, 2.0)
THEME_OPTIONS = (('light', 'Light'), ('dark', 'Dark'), ('system', 'Follow System'))
VOICE_SAMPLE_TEXT = "This is my voice, and I'll be reading you the thoughts."
IDLE_UNLOAD_OPTIONS = (
    (45, 'After 45 seconds (lowest RAM)'),
    (180, 'After 3 minutes (recommended)'),
    (600, 'After 10 minutes'),
    (0, 'Never unload while open'),
)


def _label(text, name='', wrap=False):
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(wrap)
    return item


def greeting_for(name='', now=None):
    hour = (now or datetime.now()).hour
    salutation = 'Good morning' if hour < 12 else ('Good afternoon' if hour < 18 else 'Good evening')
    clean = (name or '').strip()
    return f'{salutation}, {clean}' if clean else f'{salutation}'


class _ActionCard(QFrame):
    clicked = Signal()

    def __init__(self, icon_name, title, subtitle):
        super().__init__()
        self.setObjectName('actionCard')
        self.setCursor(Qt.PointingHandCursor)
        self.icon_name = icon_name
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.glyph = QLabel()
        self.glyph.setFixedSize(26, 26)
        top.addWidget(self.glyph)
        self.title_lbl = _label(title, 'cardTitle')
        top.addWidget(self.title_lbl, 1)
        layout.addLayout(top)
        self.sub_lbl = _label(subtitle, 'cardSub', wrap=True)
        layout.addWidget(self.sub_lbl)
        layout.addStretch()

    def apply_theme(self, theme):
        p = palette_for(theme)
        self.glyph.setPixmap(icon(self.icon_name, p['accent'], 22).pixmap(24, 24))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class WelcomeView(QScrollArea):
    """First-run onboarding view where the user sets their name, theme, voice, and memory mode."""
    completed = Signal(dict)
    themePreview = Signal(str)
    voicePreview = Signal(str, float)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName('scrollBody')
        self.setWidget(body)
        outer = QVBoxLayout(body)
        outer.setContentsMargins(32, 36, 32, 36)
        outer.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame()
        card.setObjectName('welcomeCard')
        card.setFixedWidth(540)
        form_wrap = QVBoxLayout(card)
        form_wrap.setContentsMargins(34, 30, 34, 30)
        form_wrap.setSpacing(16)

        self.logo = QLabel()
        self.logo.setFixedSize(44, 44)
        form_wrap.addWidget(self.logo)
        form_wrap.addWidget(_label('Welcome to Folio', 'welcomeTitle'))
        form_wrap.addWidget(_label(
            'Your offline read-aloud companion for PDFs, Word documents, Markdown notes, and pasted chats. '
            'Personalize a few preferences to get started.', 'secondary', wrap=True))

        div = QFrame()
        div.setObjectName('divider')
        form_wrap.addWidget(div)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText('Your name (e.g. Alex)')
        self.name_input.setAccessibleName('Your name')
        form.addRow('Your name', self.name_input)

        self.theme_combo = QComboBox()
        self.theme_combo.setAccessibleName('App theme')
        for code, title in THEME_OPTIONS:
            self.theme_combo.addItem(title, code)
        follow_list_palette(self.theme_combo)
        self.theme_combo.currentIndexChanged.connect(
            lambda _: self.themePreview.emit(self.theme_combo.currentData()))
        form.addRow('Appearance', self.theme_combo)

        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)
        self.voice_combo = QComboBox()
        self.voice_combo.setAccessibleName('Default narration voice')
        for vid, vname in BUILTIN_VOICES.items():
            self.voice_combo.addItem(vname, vid)
        follow_list_palette(self.voice_combo)
        voice_row.addWidget(self.voice_combo, 1)
        self.preview_btn = QPushButton('Preview')
        self.preview_btn.setFixedWidth(104)
        self.preview_btn.setCursor(Qt.PointingHandCursor)
        self.preview_btn.setToolTip('Hear a sample of the selected voice')
        self.preview_btn.clicked.connect(self._preview_voice)
        voice_row.addWidget(self.preview_btn)
        form.addRow('Default voice', voice_row)

        self.speed_combo = QComboBox()
        self.speed_combo.setAccessibleName('Default listening speed')
        for rate in SPEED_OPTIONS:
            self.speed_combo.addItem(f'{rate:g}×', rate)
        self.speed_combo.setCurrentIndex(self.speed_combo.findData(1.0))
        follow_list_palette(self.speed_combo)
        form.addRow('Default speed', self.speed_combo)

        self.memory_combo = QComboBox()
        self.memory_combo.setAccessibleName('Memory profile')
        self.memory_combo.addItem('Balanced (Recommended)', 'balanced')
        self.memory_combo.addItem('Low RAM (Power Saver)', 'low_ram')
        follow_list_palette(self.memory_combo)
        form.addRow('Memory mode', self.memory_combo)

        form_wrap.addLayout(form)
        form_wrap.addWidget(_label(
            'You can change your name, theme, voices, or RAM settings anytime in Settings.',
            'fieldHint', wrap=True))

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.start_btn = QPushButton('Start Listening')
        self.start_btn.setObjectName('primary')
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self._finish)
        actions.addWidget(self.start_btn)
        form_wrap.addLayout(actions)

        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

    def set_app_icon(self, app_icon):
        self.logo.setPixmap(app_icon.pixmap(44, 44))

    def load_values(self, name, theme, voice, speed, memory_mode, voices=None):
        self.name_input.setText(name or '')
        if voices is not None:
            self.voice_combo.clear()
            for vid, vname in voices:
                self.voice_combo.addItem(vname, vid)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(theme)))
        self.theme_combo.blockSignals(False)
        self.voice_combo.setCurrentIndex(max(0, self.voice_combo.findData(voice)))
        self.speed_combo.setCurrentIndex(max(0, self.speed_combo.findData(speed)))
        self.memory_combo.setCurrentIndex(max(0, self.memory_combo.findData(memory_mode)))

    def set_preview_playing(self, playing, theme='light'):
        p = palette_for(theme)
        self.preview_btn.setText('Stop' if playing else 'Preview')
        self.preview_btn.setIcon(icon('pause' if playing else 'play', p['icon'], 15))

    def _preview_voice(self):
        self.voicePreview.emit(str(self.voice_combo.currentData() or ''), float(self.speed_combo.currentData() or 1.0))

    def _finish(self):
        self.completed.emit({
            'userName': self.name_input.text().strip(),
            'theme': self.theme_combo.currentData(),
            'narrationVoice': self.voice_combo.currentData(),
            'speed': self.speed_combo.currentData(),
            'memoryMode': self.memory_combo.currentData(),
        })


class HomeView(QScrollArea):
    """Personalized Home dashboard with quick actions, resume card, favorites, and recents."""
    openFile = Signal()
    openPath = Signal(str)
    openPaste = Signal(bool)
    continueListening = Signal()
    openGuide = Signal()
    openSettings = Signal()
    toggleFavorite = Signal(str)
    removeRecent = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.active_filter = 'all'
        self._last_state = None

        body = QWidget()
        body.setObjectName('scrollBody')
        self.setWidget(body)
        wrap = QVBoxLayout(body)
        wrap.setContentsMargins(32, 26, 32, 28)
        wrap.setSpacing(22)

        # Hero banner
        hero = QFrame()
        hero.setObjectName('heroCard')
        hero_l = QVBoxLayout(hero)
        hero_l.setContentsMargins(28, 24, 28, 24)
        hero_l.setSpacing(10)

        self.greeting = _label('Welcome to Folio', 'heroGreeting', wrap=True)
        hero_l.addWidget(self.greeting)
        self.subtitle = _label(
            'Listen to PDFs, Word documents, Markdown notes, or pasted chats — completely offline.',
            'heroSub', wrap=True)
        hero_l.addWidget(self.subtitle)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(10)
        self.voice_chip = _label('Voice: Heart', 'heroMeta')
        self.speed_chip = _label('Speed: 1×', 'heroMeta')
        self.memory_chip = _label('Balanced RAM', 'heroMeta')
        meta_row.addWidget(self.voice_chip)
        meta_row.addWidget(self.speed_chip)
        meta_row.addWidget(self.memory_chip)
        meta_row.addStretch(1)

        self.resume_hero_btn = QPushButton('Continue Listening')
        self.resume_hero_btn.setObjectName('selection')
        self.resume_hero_btn.setCursor(Qt.PointingHandCursor)
        self.resume_hero_btn.clicked.connect(self.continueListening)
        meta_row.addWidget(self.resume_hero_btn)
        hero_l.addLayout(meta_row)
        wrap.addWidget(hero)

        # Quick action cards
        wrap.addWidget(_label('Start Listening', 'sectionTitle'))
        grid = QGridLayout()
        grid.setSpacing(14)
        self.card_open = _ActionCard('open', 'Open Document', 'PDF, Microsoft Word (.docx), Markdown (.md), or Text (.txt)')
        self.card_paste = _ActionCard('paste', 'Paste & Listen', 'Paste a chat, article, or study notes and hear it read aloud')
        self.card_clip = _ActionCard('sparkles', 'Clipboard Quick Play', 'Instantly narrate whatever text is currently on your clipboard')
        self.card_guide = _ActionCard('book', 'Reading Guide', 'Open the built-in 2-page interactive listening guide')
        self.action_cards = (self.card_open, self.card_paste, self.card_clip, self.card_guide)
        self.card_open.clicked.connect(self.openFile)
        self.card_paste.clicked.connect(lambda: self.openPaste.emit(False))
        self.card_clip.clicked.connect(lambda: self.openPaste.emit(True))
        self.card_guide.clicked.connect(self.openGuide)
        for idx, card in enumerate(self.action_cards):
            grid.addWidget(card, idx // 2, idx % 2)
        wrap.addLayout(grid)

        # Library header + filter pills
        lib_head = QHBoxLayout()
        lib_head.setSpacing(8)
        lib_head.addWidget(_label('Your Library', 'sectionTitle'))
        lib_head.addStretch(1)
        self.filter_btns = {}
        for code, title in (('all', 'All Recent'), ('favorites', 'Favorites'), ('pdf', 'PDF'), ('docs', 'Word && MD')):
            btn = QPushButton(title)
            btn.setObjectName('pill')
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, c=code: self._set_filter(c))
            self.filter_btns[code] = btn
            lib_head.addWidget(btn)
        wrap.addLayout(lib_head)

        self.library_box = QVBoxLayout()
        self.library_box.setSpacing(9)
        wrap.addLayout(self.library_box)
        wrap.addStretch(1)

    def _set_filter(self, code):
        self.active_filter = code
        if self._last_state:
            self.refresh(**self._last_state)

    def refresh(self, user_name, voice_label, speed, low_ram, recents, favorites, last_doc, theme):
        self._last_state = dict(
            user_name=user_name, voice_label=voice_label, speed=speed, low_ram=low_ram,
            recents=list(recents), favorites=set(favorites), last_doc=last_doc, theme=theme,
        )
        p = palette_for(theme)
        self.greeting.setText(greeting_for(user_name))
        self.voice_chip.setText(f'Voice: {voice_label}')
        self.speed_chip.setText(f'Speed: {speed:g}×')
        self.memory_chip.setText('Low RAM mode' if low_ram else 'Balanced RAM')
        if last_doc:
            self.resume_hero_btn.setText(f'Continue: {last_doc["title"][:28]}')
            self.resume_hero_btn.setToolTip(last_doc['path'])
        else:
            self.resume_hero_btn.setText('Try Reading Guide')
            self.resume_hero_btn.setToolTip('Open the built-in reading guide')

        for card in self.action_cards:
            card.apply_theme(theme)

        for code, btn in self.filter_btns.items():
            btn.setProperty('active', code == self.active_filter)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        while self.library_box.count():
            item = self.library_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        fav_set = set(favorites)
        filtered = []
        for entry in recents:
            path = entry['path']
            badge = format_badge(path)
            if self.active_filter == 'favorites' and path not in fav_set:
                continue
            if self.active_filter == 'pdf' and badge != 'PDF':
                continue
            if self.active_filter == 'docs' and badge not in ('WORD', 'MD', 'TXT'):
                continue
            filtered.append(entry)

        if not filtered:
            empty = QFrame()
            empty.setObjectName('card')
            el = QVBoxLayout(empty)
            el.setContentsMargins(20, 22, 20, 22)
            msg = ('Star any document to pin it to Favorites.'
                   if self.active_filter == 'favorites'
                   else 'Drop any PDF, Word (.docx), Markdown (.md), or Text file here, or click Open Document above.')
            el.addWidget(_label(msg, 'secondary', wrap=True))
            self.library_box.addWidget(empty)
            return

        for entry in filtered:
            path = entry['path']
            is_fav = path in fav_set
            row = QFrame()
            row.setObjectName('libraryRow')
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 11, 14, 11)
            rl.setSpacing(12)

            badge = _label(format_badge(path), 'badge')
            rl.addWidget(badge)

            info = QVBoxLayout()
            info.setSpacing(2)
            title_btn = QPushButton(entry['title'])
            title_btn.setObjectName('flat')
            title_btn.setCursor(Qt.PointingHandCursor)
            title_btn.setStyleSheet('text-align: left; font-weight: 600; padding: 0;')
            title_btn.clicked.connect(lambda _=False, p_=path: self.openPath.emit(p_))
            info.addWidget(title_btn)
            meta = entry.get('progress') or str(Path(path).parent)
            info.addWidget(_label(meta, 'fieldHint'))
            rl.addLayout(info, 1)

            open_btn = QPushButton('Listen')
            open_btn.setCursor(Qt.PointingHandCursor)
            open_btn.clicked.connect(lambda _=False, p_=path: self.openPath.emit(p_))
            rl.addWidget(open_btn)

            star_btn = QPushButton()
            star_btn.setObjectName('flat')
            star_btn.setCursor(Qt.PointingHandCursor)
            star_btn.setIcon(icon('star_filled' if is_fav else 'star',
                                  p['warm'] if is_fav else p['text_muted'], 18))
            star_btn.setToolTip('Remove from Favorites' if is_fav else 'Add to Favorites')
            star_btn.clicked.connect(lambda _=False, p_=path: self.toggleFavorite.emit(p_))
            rl.addWidget(star_btn)

            del_btn = QPushButton()
            del_btn.setObjectName('flat')
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setIcon(icon('trash', p['text_muted'], 17))
            del_btn.setToolTip('Remove from Recent')
            del_btn.clicked.connect(lambda _=False, p_=path: self.removeRecent.emit(p_))
            rl.addWidget(del_btn)

            self.library_box.addWidget(row)


class _PasteEditor(QPlainTextEdit):
    """Plain text editor that notifies its parent whenever text is pasted via clipboard."""
    pasted = Signal()

    def insertFromMimeData(self, source):
        super().insertFromMimeData(source)
        if source.hasText():
            self.pasted.emit()


class PasteView(QWidget):
    """Studio for pasting any text, Markdown, or chat transcript and playing it aloud."""
    playRequested = Signal(str, bool, bool, int)
    playSelection = Signal()
    selectionChanged = Signal(bool)
    stopRequested = Signal()
    openAsDocument = Signal(str, bool)
    exportAudio = Signal(str, bool)

    def __init__(self):
        super().__init__()
        self._theme = 'light'
        self._speed = 1.0
        self._preview_pos = 0
        self._view_mode = 'edit'

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QFrame()
        bar.setObjectName('pasteBar')
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 10, 20, 10)
        bl.setSpacing(10)

        self.paste_play_btn = QPushButton('Paste && Play')
        self.paste_play_btn.setObjectName('primary')
        self.paste_play_btn.setCursor(Qt.PointingHandCursor)
        self.paste_play_btn.clicked.connect(self.paste_and_play)
        bl.addWidget(self.paste_play_btn)

        self.play_btn = QPushButton('Play Text')
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.clicked.connect(lambda: self._emit_play(from_cursor=False))
        bl.addWidget(self.play_btn)

        self.from_cursor_btn = QPushButton('Play from Cursor')
        self.from_cursor_btn.setCursor(Qt.PointingHandCursor)
        self.from_cursor_btn.clicked.connect(lambda: self._emit_play(from_cursor=True))
        bl.addWidget(self.from_cursor_btn)

        bl.addSpacing(8)
        self.edit_tab_btn = QPushButton('Edit')
        self.edit_tab_btn.setObjectName('pill')
        self.edit_tab_btn.setCursor(Qt.PointingHandCursor)
        self.edit_tab_btn.clicked.connect(lambda: self.set_view_mode('edit'))
        bl.addWidget(self.edit_tab_btn)

        self.preview_tab_btn = QPushButton('MD Preview')
        self.preview_tab_btn.setObjectName('pill')
        self.preview_tab_btn.setCursor(Qt.PointingHandCursor)
        self.preview_tab_btn.clicked.connect(lambda: self.set_view_mode('preview'))
        bl.addWidget(self.preview_tab_btn)

        bl.addStretch(1)

        self.reader_btn = QPushButton('Open in Reader')
        self.reader_btn.setCursor(Qt.PointingHandCursor)
        self.reader_btn.clicked.connect(lambda: self.openAsDocument.emit(
            self.editor.toPlainText(), self.chat_mode.isChecked()))
        bl.addWidget(self.reader_btn)

        self.export_btn = QPushButton('Export Audio')
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(lambda: self.exportAudio.emit(
            self.editor.toPlainText(), self.chat_mode.isChecked()))
        bl.addWidget(self.export_btn)

        self.clear_btn = QPushButton('Clear')
        self.clear_btn.setObjectName('flat')
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_text)
        bl.addWidget(self.clear_btn)
        layout.addWidget(bar)

        content = QVBoxLayout()
        content.setContentsMargins(24, 18, 24, 20)
        content.setSpacing(12)

        opts = QHBoxLayout()
        opts.setSpacing(16)
        self.chat_mode = QCheckBox('Smart chat && Markdown cleanup')
        self.chat_mode.setChecked(True)
        self.chat_mode.toggled.connect(self._update_stats)
        opts.addWidget(self.chat_mode)

        self.multi_voice = QCheckBox('Distinct voices per chat speaker')
        self.multi_voice.setChecked(True)
        self.multi_voice.toggled.connect(self._update_stats)
        opts.addWidget(self.multi_voice)
        opts.addStretch(1)

        self.stats_label = _label('Paste text or a chat to begin', 'fieldHint')
        opts.addWidget(self.stats_label)
        content.addLayout(opts)

        self.mode_stack = QStackedWidget()
        self.editor = _PasteEditor()
        self.editor.setObjectName('pasteEditor')
        self.editor.setPlaceholderText(
            'Paste any chat conversation, Markdown guide, table, article, or study notes here...\n\n'
            'Markdown text automatically renders in MD Preview when pasted.\n\n'
            'Example chat:\n'
            'Alice: Can you explain how spaced repetition helps listening learners?\n'
            'Bob: Listening to concise summaries at spaced intervals reinforces recall naturally.'
        )
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.pasted.connect(self._on_pasted)
        self.editor.selectionChanged.connect(self._sync_selection)
        self.editor.setContextMenuPolicy(Qt.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.editor, pos))
        self.mode_stack.addWidget(self.editor)

        self.preview = QTextBrowser()
        self.preview.setObjectName('pastePreview')
        self.preview.setOpenLinks(False)
        self.preview.selectionChanged.connect(self._sync_selection)
        self.preview.setContextMenuPolicy(Qt.CustomContextMenu)
        self.preview.customContextMenuRequested.connect(lambda pos: self._show_context_menu(self.preview, pos))
        paste_in_preview = QShortcut(QKeySequence.Paste, self.preview)
        paste_in_preview.setContext(Qt.WidgetWithChildrenShortcut)
        paste_in_preview.activated.connect(self._paste_from_clipboard)
        self.mode_stack.addWidget(self.preview)

        self.selection_btn = QPushButton('Play selection', self.mode_stack)
        self.selection_btn.setObjectName('selection')
        self.selection_btn.setIcon(icon('play', '#ffffff'))
        self.selection_btn.setCursor(Qt.PointingHandCursor)
        self.selection_btn.clicked.connect(self.playSelection.emit)
        self.selection_btn.hide()

        content.addWidget(self.mode_stack, 1)
        layout.addLayout(content, 1)
        self.set_view_mode('edit')

    def set_theme(self, theme):
        self._theme = theme
        if self._view_mode == 'preview' or self.editor.toPlainText().strip():
            self._render_preview()

    def set_speed(self, speed):
        self._speed = speed or 1.0
        self._update_stats()

    def set_multi_voice_default(self, enabled):
        self.multi_voice.setChecked(bool(enabled))

    def set_view_mode(self, mode):
        self._view_mode = 'preview' if mode == 'preview' else 'edit'
        if self._view_mode == 'preview':
            self._render_preview()
            self.mode_stack.setCurrentWidget(self.preview)
        else:
            self.mode_stack.setCurrentWidget(self.editor)
        for btn, active in ((self.edit_tab_btn, self._view_mode == 'edit'),
                            (self.preview_tab_btn, self._view_mode == 'preview')):
            btn.setProperty('active', active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.from_cursor_btn.setEnabled(self._view_mode == 'edit')
        self._sync_selection()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.selection_btn.isVisible():
            self._position_selection_btn()

    def _position_selection_btn(self):
        self.selection_btn.adjustSize()
        x = max(8, (self.mode_stack.width() - self.selection_btn.width()) // 2)
        y = max(8, self.mode_stack.height() - self.selection_btn.height() - 14)
        self.selection_btn.move(x, y)
        self.selection_btn.raise_()

    def _sync_selection(self):
        has_sel = bool(self.selected_text())
        self.selection_btn.setVisible(has_sel)
        if has_sel:
            self._position_selection_btn()
        self.selectionChanged.emit(has_sel)

    def _show_context_menu(self, widget, pos):
        menu = widget.createStandardContextMenu()
        if self.selected_text():
            play_act = QAction('Play selection', menu)
            play_act.triggered.connect(self.playSelection.emit)
            first = menu.actions()[0] if menu.actions() else None
            if first is not None:
                menu.insertAction(first, play_act)
                menu.insertSeparator(first)
            else:
                menu.addAction(play_act)
        menu.exec(widget.mapToGlobal(pos))

    def _render_preview(self):
        text = self.editor.toPlainText()
        self.preview.setHtml(markdown_preview_html(text, theme=self._theme))
        self._preview_pos = 0

    def _on_text_changed(self):
        self._preview_pos = 0
        self._update_stats()
        if self._view_mode == 'preview':
            self._render_preview()

    def _on_pasted(self):
        text = self.editor.toPlainText()
        if looks_like_markdown(text):
            self.set_view_mode('preview')

    def _paste_from_clipboard(self):
        clip = QApplication.clipboard().text()
        if clip and clip.strip():
            self.editor.setPlainText(clip)
            self.set_view_mode('preview' if looks_like_markdown(clip) else 'edit')

    def paste_and_play(self):
        clip = QApplication.clipboard().text()
        if clip and clip.strip():
            self.editor.setPlainText(clip)
            if looks_like_markdown(clip):
                self.set_view_mode('preview')
        self._emit_play(from_cursor=False)

    def clear_text(self):
        self.stopRequested.emit()
        self.editor.clear()
        self.preview.clear()
        self.set_view_mode('edit')
        self.highlight_span(None, None, False, False)

    def _emit_play(self, from_cursor=False):
        text = self.editor.toPlainText()
        self._preview_pos = 0
        cursor_pos = self.editor.textCursor().position() if (from_cursor and self._view_mode == 'edit') else 0
        self.playRequested.emit(text, self.chat_mode.isChecked(), self.multi_voice.isChecked(), cursor_pos)

    def _update_stats(self):
        text = self.editor.toPlainText()
        words = len(text.split())
        if not words:
            self.stats_label.setText('Paste text or a chat to begin')
            return
        minutes = max(1, round(words / (155 * max(0.5, self._speed))))
        segs = parse_paste_segments(text, chat_mode=self.chat_mode.isChecked())
        speakers = sorted({s.speaker for s in segs if s.speaker})
        parts = [f'{words:,} words', f'~{minutes} min listen']
        if speakers:
            parts.append(f'{len(speakers)} speaker' + ('s' if len(speakers) != 1 else ''))
        self.stats_label.setText(' · '.join(parts))

    def selected_text(self):
        """Return currently selected text in whichever Paste view (Edit or MD Preview) is active."""
        widget = self.preview if self._view_mode == 'preview' else self.editor
        return widget.textCursor().selectedText().replace('\u2029', '\n').strip()

    def selected_range(self):
        """Return (selected_text, editor_base_offset) for accurate playback & highlighting."""
        widget = self.preview if self._view_mode == 'preview' else self.editor
        cursor = widget.textCursor()
        raw = cursor.selectedText().replace('\u2029', '\n')
        stripped = raw.strip()
        if not stripped:
            return '', 0
        if self._view_mode == 'edit':
            lead = len(raw) - len(raw.lstrip())
            return stripped, cursor.selectionStart() + lead
        self._preview_pos = max(0, cursor.selectionStart())
        return stripped, 0

    def visible_cursor_offset(self):
        """Estimate the source offset corresponding to the top visible text in MD Preview, or cursor in Edit."""
        if self._view_mode == 'edit':
            return self.editor.textCursor().position()
        top_cursor = self.preview.cursorForPosition(self.preview.viewport().rect().topLeft())
        block_text = top_cursor.block().text().strip()
        if not block_text:
            return 0
        words = block_text.split()
        raw = self.editor.toPlainText()
        for count in (6, 4, 3, 2):
            if len(words) >= count:
                needle = ' '.join(words[:count])
                idx = raw.find(needle)
                if idx >= 0:
                    return idx
        return 0

    def _highlight_in_preview(self, raw_slice, spoken_text, follow, dark):
        doc = self.preview.document()
        plain = doc.toPlainText()
        raw_clean = ' '.join(
            (raw_slice or '').replace('**', '').replace('__', '').replace('*', '').replace('`', '').split()
        )
        words = (spoken_text or raw_clean).split()

        # 1. Try exact full-sentence match first (fast path when formatting matches cleanly).
        found = QTextCursor()
        for full in (spoken_text, raw_clean):
            if full and len(full) >= 3:
                hit = doc.find(full, self._preview_pos)
                if hit.isNull():
                    hit = doc.find(full, 0)
                if not hit.isNull():
                    found = hit
                    break

        # 2. If markdown/brackets/table headers differed, span start-anchor -> end-anchor!
        if found.isNull() and words:
            start_hit = QTextCursor()
            head_candidates = []
            for k in (6, 5, 4, 3, 2, 1):
                if len(words) >= k:
                    head_candidates.append(' '.join(words[:k]))
            first_clause = (spoken_text or '').split('।')[0].split('.')[0].strip()
            if first_clause:
                head_candidates.append(first_clause)
            first_word = words[0].rstrip('.!?,;:।॥')
            if first_word:
                head_candidates.append(first_word)

            for head in head_candidates:
                hit = doc.find(head, self._preview_pos)
                if hit.isNull():
                    hit = doc.find(head, 0)
                if not hit.isNull():
                    start_hit = hit
                    break

            if not start_hit.isNull():
                # If inside a table, start_hit already identifies the exact row (expanded to all cells below).
                if start_hit.currentTable() is not None:
                    found = start_hit
                else:
                    # Look for the sentence's closing words after start_hit within a reasonable window.
                    end_pos = start_hit.selectionEnd()
                    search_limit = min(len(plain), start_hit.selectionStart() + max(len(spoken_text or ''), len(raw_clean)) + 160)
                    if len(words) >= 2:
                        tail_candidates = []
                        for k in (5, 4, 3, 2, 1):
                            if len(words) >= k:
                                tail = ' '.join(words[-k:])
                                tail_candidates.append(tail)
                                stripped_tail = tail.rstrip('.!?,;:')
                                if stripped_tail and stripped_tail != tail:
                                    tail_candidates.append(stripped_tail)
                        for tail in tail_candidates:
                            tail_hit = doc.find(tail, start_hit.selectionStart())
                            if not tail_hit.isNull() and tail_hit.selectionEnd() <= search_limit:
                                end_pos = max(end_pos, tail_hit.selectionEnd())
                                # Include trailing punctuation (e.g. '].' or '.') immediately following the match.
                                while end_pos < search_limit and plain[end_pos] in '])"\'.,!?':
                                    end_pos += 1
                                break
                    if end_pos == start_hit.selectionEnd():
                        blk_end = start_hit.block().position() + start_hit.block().length() - 1
                        end_pos = min(search_limit, max(end_pos, blk_end))
                    found = QTextCursor(doc)
                    found.setPosition(start_hit.selectionStart())
                    found.setPosition(min(len(plain), end_pos), QTextCursor.KeepAnchor)

        if found.isNull():
            self.preview.setExtraSelections([])
            return

        self._preview_pos = max(0, found.selectionEnd())
        color = QColor(212, 134, 58, 125) if dark else QColor(240, 177, 62, 120)
        fmt = QTextCharFormat()
        fmt.setBackground(color)

        table = found.currentTable()
        selections = []
        if table is not None:
            # Highlight every cell in the active table row!
            cell = table.cellAt(found)
            row = cell.row()
            for col in range(table.columns()):
                c = table.cellAt(row, col)
                cur = c.firstCursorPosition()
                cur.setPosition(c.lastCursorPosition().position(), QTextCursor.KeepAnchor)
                sel = QTextEdit.ExtraSelection()
                sel.cursor = cur
                sel.format = fmt
                selections.append(sel)
            scroll_cursor = table.cellAt(row, 0).firstCursorPosition()
            scroll_cursor.clearSelection()
        else:
            sel = QTextEdit.ExtraSelection()
            sel.cursor = found
            sel.format = fmt
            selections.append(sel)
            scroll_cursor = QTextCursor(found)
            scroll_cursor.clearSelection()

        self.preview.setExtraSelections(selections)
        if follow:
            self.preview.setTextCursor(scroll_cursor)
            self.preview.ensureCursorVisible()

    def highlight_span(self, start, end, follow=True, dark=False, spoken_text=''):
        if start is None or end is None or start >= end:
            self.editor.setExtraSelections([])
            self.preview.setExtraSelections([])
            self._preview_pos = 0
            return
        full_text = self.editor.toPlainText()
        cursor = self.editor.textCursor()
        cursor.setPosition(max(0, start))
        cursor.setPosition(min(len(full_text), end), QTextCursor.KeepAnchor)
        sel = QTextEdit.ExtraSelection()
        sel.cursor = cursor
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(212, 134, 58, 125) if dark else QColor(240, 177, 62, 120))
        sel.format = fmt
        self.editor.setExtraSelections([sel])
        if self._view_mode == 'edit' and follow:
            scroll_cur = QTextCursor(cursor)
            scroll_cur.clearSelection()
            self.editor.setTextCursor(scroll_cur)
            self.editor.ensureCursorVisible()
        if self._view_mode == 'preview':
            self._highlight_in_preview(full_text[start:end], spoken_text, follow, dark)


class SettingsView(QScrollArea):
    """Settings page for profile, theme, narration models, reading behavior, and RAM optimization."""
    settingsChanged = Signal(dict)
    voicePreview = Signal(str, float)
    importVoice = Signal()
    removeVoice = Signal(str)
    freeMemory = Signal()
    rerunWelcome = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self._loading = False

        body = QWidget()
        body.setObjectName('scrollBody')
        self.setWidget(body)
        wrap = QVBoxLayout(body)
        wrap.setContentsMargins(32, 24, 32, 28)
        wrap.setSpacing(18)

        wrap.addWidget(_label('Settings', 'welcomeTitle'))
        wrap.addWidget(_label('Customize appearance, default narration models, and memory usage.', 'secondary'))

        # 1. Profile card
        profile_card, pf = self._section('Profile')
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText('Your display name')
        self.name_input.editingFinished.connect(self._emit)
        pf.addRow('Display name', self.name_input)

        welcome_btn = QPushButton('Run Welcome Setup Again')
        welcome_btn.setCursor(Qt.PointingHandCursor)
        welcome_btn.clicked.connect(self.rerunWelcome)
        pf.addRow('Onboarding', welcome_btn)
        wrap.addWidget(profile_card)

        # 2. Appearance card
        theme_card, tf = self._section('Appearance')
        self.theme_combo = QComboBox()
        for code, title in THEME_OPTIONS:
            self.theme_combo.addItem(title, code)
        follow_list_palette(self.theme_combo)
        self.theme_combo.currentIndexChanged.connect(self._emit)
        tf.addRow('Theme', self.theme_combo)

        self.night_pages = QCheckBox('Invert bright PDF pages when Dark theme is active')
        self.night_pages.toggled.connect(self._emit)
        tf.addRow('Night reading', self.night_pages)
        wrap.addWidget(theme_card)

        # 3. Voice & Models card
        voice_card, vf = self._section('Default Voice & Models')
        voice_row = QHBoxLayout()
        voice_row.setSpacing(8)
        self.voice_combo = QComboBox()
        follow_list_palette(self.voice_combo)
        self.voice_combo.currentIndexChanged.connect(self._emit)
        voice_row.addWidget(self.voice_combo, 1)
        self.preview_btn = QPushButton('Preview')
        self.preview_btn.setFixedWidth(104)
        self.preview_btn.setCursor(Qt.PointingHandCursor)
        self.preview_btn.setToolTip('Hear a sample of the selected voice')
        self.preview_btn.clicked.connect(
            lambda: self.voicePreview.emit(str(self.voice_combo.currentData() or ''),
                                           float(self.speed_combo.currentData() or 1.0)))
        voice_row.addWidget(self.preview_btn)
        vf.addRow('Default voice', voice_row)

        voice_btns = QHBoxLayout()
        import_btn = QPushButton('Import Piper Voice (.onnx)…')
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self.importVoice)
        voice_btns.addWidget(import_btn)
        self.remove_voice_btn = QPushButton('Remove Selected Imported Voice')
        self.remove_voice_btn.setCursor(Qt.PointingHandCursor)
        self.remove_voice_btn.clicked.connect(lambda: self.removeVoice.emit(str(self.voice_combo.currentData() or '')))
        voice_btns.addWidget(self.remove_voice_btn)
        voice_btns.addStretch(1)
        vf.addRow('Custom models', voice_btns)

        self.speed_combo = QComboBox()
        for rate in SPEED_OPTIONS:
            self.speed_combo.addItem(f'{rate:g}×', rate)
        follow_list_palette(self.speed_combo)
        self.speed_combo.currentIndexChanged.connect(self._emit)
        vf.addRow('Default speed', self.speed_combo)

        vol_row = QHBoxLayout()
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.valueChanged.connect(self._volume_moved)
        vol_row.addWidget(self.volume_slider, 1)
        self.volume_lbl = _label('85%', 'fieldHint')
        vol_row.addWidget(self.volume_lbl)
        vf.addRow('Default volume', vol_row)

        self.multi_voice = QCheckBox('Use distinct built-in voices for different speakers in pasted chats')
        self.multi_voice.toggled.connect(self._emit)
        vf.addRow('Chat narration', self.multi_voice)

        self.model_status = _label('', 'fieldHint', wrap=True)
        vf.addRow('Kokoro model', self.model_status)
        wrap.addWidget(voice_card)

        # 4. Reading & Startup card
        read_card, rf = self._section('Reading & Startup')
        self.startup_combo = QComboBox()
        self.startup_combo.addItem('Home dashboard', 'home')
        self.startup_combo.addItem('Reopen last document directly', 'reader')
        follow_list_palette(self.startup_combo)
        self.startup_combo.currentIndexChanged.connect(self._emit)
        rf.addRow('On launch', self.startup_combo)

        self.follow_default = QCheckBox('Follow highlighted text during narration by default')
        self.follow_default.toggled.connect(self._emit)
        rf.addRow('Highlighting', self.follow_default)

        self.auto_ocr = QCheckBox('Automatically run offline English OCR on scanned PDF pages')
        self.auto_ocr.toggled.connect(self._emit)
        rf.addRow('Scanned PDFs', self.auto_ocr)

        self.check_updates = QCheckBox('Check GitHub Releases for newer versions once a day')
        self.check_updates.toggled.connect(self._emit)
        if in_flatpak():
            self.check_updates.setEnabled(False)
            self.check_updates.setText('Managed automatically by Flatpak updates')
        rf.addRow('Updates', self.check_updates)
        wrap.addWidget(read_card)

        # 5. Performance & RAM card
        ram_card, mf = self._section('Performance & Memory (RAM)')
        self.memory_combo = QComboBox()
        self.memory_combo.addItem('Balanced (5-page cache, 4 CPU threads)', 'balanced')
        self.memory_combo.addItem('Low RAM (3-page cache, arena off, 2 CPU threads)', 'low_ram')
        follow_list_palette(self.memory_combo)
        self.memory_combo.currentIndexChanged.connect(self._emit)
        mf.addRow('Memory mode', self.memory_combo)

        self.idle_unload = QComboBox()
        for secs, label_text in IDLE_UNLOAD_OPTIONS:
            self.idle_unload.addItem(label_text, secs)
        follow_list_palette(self.idle_unload)
        self.idle_unload.currentIndexChanged.connect(self._emit)
        mf.addRow('Unload idle voice', self.idle_unload)

        self.device_label = _label('', 'fieldHint')
        mf.addRow('Acceleration', self.device_label)

        mem_row = QHBoxLayout()
        self.ram_label = _label('', 'fieldHint')
        mem_row.addWidget(self.ram_label, 1)
        free_btn = QPushButton('Free Cached Memory Now')
        free_btn.setCursor(Qt.PointingHandCursor)
        free_btn.clicked.connect(self.freeMemory)
        mem_row.addWidget(free_btn)
        mf.addRow('Current usage', mem_row)
        wrap.addWidget(ram_card)

        wrap.addStretch(1)

    def _section(self, title):
        card = QFrame()
        card.setObjectName('settingsCard')
        outer = QVBoxLayout(card)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(12)
        outer.addWidget(_label(title, 'sectionTitle'))
        form = QFormLayout()
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        outer.addLayout(form)
        return card, form

    def _volume_moved(self, value):
        self.volume_lbl.setText(f'{value}%')
        if not self._loading:
            self._emit()

    def set_preview_playing(self, playing, theme='light'):
        p = palette_for(theme)
        self.preview_btn.setText('Stop' if playing else 'Preview')
        self.preview_btn.setIcon(icon('pause' if playing else 'play', p['icon'], 15))

    def refresh_ram_readout(self):
        rss = process_rss_mb()
        self.ram_label.setText(f'Using ~{rss:.0f} MiB RAM' if rss is not None else 'RAM info unavailable')
        prov, label = detect_compute_device()
        if prov != 'CPUExecutionProvider':
            self.device_label.setText(f'{label} · automatic CPU fallback')
        else:
            self.device_label.setText(f'{label} · automatic GPU acceleration when available')
        models = model_dir()
        ready = (models / 'kokoro-v1.0.onnx').is_file() and (models / 'voices-v1.0.bin').is_file()
        bn_status = ' · Bangladeshi VITS ready' if bangla_vits_available() else ''
        self.model_status.setText(
            f'Ready offline ({models}){bn_status}' if ready else f'Model files missing from {models}{bn_status}')

    def load_values(self, values, voices):
        self._loading = True
        try:
            self.name_input.setText(values.get('userName', ''))
            self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(values.get('theme', 'light'))))
            self.night_pages.setChecked(bool(values.get('nightPages', False)))
            self.voice_combo.clear()
            for vid, vname in voices:
                self.voice_combo.addItem(vname, vid)
            self.voice_combo.setCurrentIndex(max(0, self.voice_combo.findData(values.get('narrationVoice'))))
            self.remove_voice_btn.setEnabled(self.voice_combo.currentData() not in BUILTIN_VOICES)
            self.speed_combo.setCurrentIndex(max(0, self.speed_combo.findData(values.get('speed', 1.0))))
            vol = int(values.get('volume', 85))
            self.volume_slider.setValue(vol)
            self.volume_lbl.setText(f'{vol}%')
            self.multi_voice.setChecked(bool(values.get('multiVoiceChat', True)))
            self.startup_combo.setCurrentIndex(max(0, self.startup_combo.findData(values.get('startupView', 'home'))))
            self.follow_default.setChecked(bool(values.get('followDefault', True)))
            self.auto_ocr.setChecked(bool(values.get('autoOcr', True)))
            self.check_updates.setChecked(bool(values.get('checkUpdates', True)))
            self.memory_combo.setCurrentIndex(max(0, self.memory_combo.findData(values.get('memoryMode', 'balanced'))))
            self.idle_unload.setCurrentIndex(max(0, self.idle_unload.findData(int(values.get('idleUnloadSecs', 180)))))
            self.refresh_ram_readout()
        finally:
            self._loading = False

    def _emit(self):
        if self._loading:
            return
        self.remove_voice_btn.setEnabled(self.voice_combo.currentData() not in BUILTIN_VOICES)
        self.settingsChanged.emit({
            'userName': self.name_input.text().strip(),
            'theme': self.theme_combo.currentData(),
            'nightPages': self.night_pages.isChecked(),
            'narrationVoice': self.voice_combo.currentData(),
            'speed': self.speed_combo.currentData(),
            'volume': self.volume_slider.value(),
            'multiVoiceChat': self.multi_voice.isChecked(),
            'startupView': self.startup_combo.currentData(),
            'followDefault': self.follow_default.isChecked(),
            'autoOcr': self.auto_ocr.isChecked(),
            'checkUpdates': self.check_updates.isChecked(),
            'memoryMode': self.memory_combo.currentData(),
            'idleUnloadSecs': self.idle_unload.currentData(),
        })
