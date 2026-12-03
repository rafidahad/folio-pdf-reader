from collections import deque
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import wave

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

from .voice import Narrator


class Playback(QObject):
    changed = Signal(str)
    heard = Signal(object)
    checkpoint = Signal(int, int, int)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, parent, get_layout):
        super().__init__(parent)
        self.get_layout = get_layout
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.narrator = self.loaded_voice = None
        self.output = None
        self.volume = .85
        self.media = None
        self.buffer = None
        self.queue = deque()
        self.current = None
        self.audible = False
        self.state = 'idle'
        self.mode = None
        self.timer = QTimer(self, interval=35)
        self.timer.timeout.connect(self.pump)

    def set_state(self, value):
        self.state = value
        self.changed.emit(value)

    def start(self, mode, start, end, voice, speed, elapsed_ms=0):
        self.stop()
        self.mode, self.cursor, self.end = mode, start, end
        self.begin = start
        self.voice, self.speed = voice, speed
        self.resume_ms = elapsed_ms
        self.exhausted = False
        if QMediaDevices.defaultAudioOutput().isNull():
            self.failed.emit('Connect an audio output and try again. Audiobook export is available offline.')
            return
        if self.output is None:
            self.output = QAudioOutput(self)
            self.output.setVolume(self.volume)
        media = self.media = QMediaPlayer(self)
        media.setAudioOutput(self.output)
        media.mediaStatusChanged.connect(lambda status: self.media_status(media, status))
        media.positionChanged.connect(lambda _: self.save_position() if media is self.media else None)
        media.errorOccurred.connect(lambda _err, msg: self.error(msg) if self.media is media else None)
        self.set_state('preparing')
        self.timer.start()
        self.pump()

    def set_volume(self, volume):
        self.volume = volume
        if self.output:
            self.output.setVolume(volume)

    def render(self, passage, voice, speed, elapsed_ms=0):
        if voice != self.loaded_voice:
            self.narrator = Narrator(voice)
            self.loaded_voice = voice
        memory = BytesIO()
        with wave.open(memory, 'wb') as wav:
            wav.setparams((1, 2, self.narrator.rate, 0, 'NONE', ''))
            remaining = 2 * (elapsed_ms * self.narrator.rate // 1000)
            for pcm in self.narrator.samples(passage.text, speed):
                skip = min(remaining, len(pcm))
                remaining -= skip
                wav.writeframesraw(pcm[skip:])
            frames = wav.getnframes()
        return memory.getvalue() if frames else b''

    def next_passage(self):
        page, start = self.cursor
        last_page, last_offset = self.end
        while page <= last_page:
            layout = self.get_layout(page)
            if layout is None:
                return None
            end = last_offset if page == last_page else None
            passage = next(layout.passages(page, start, end), None)
            if passage:
                self.cursor = (page, passage.end)
                return passage
            page, start = page+1, 0
            self.cursor = page, start
        self.exhausted = True
        return None

    def pump(self):
        if self.state in ('idle', 'paused'):
            return
        try:
            while len(self.queue) < 2 and not self.exhausted:
                passage = self.next_passage()
                if passage is None:
                    break
                offset = self.resume_ms if (passage.page, passage.start) == self.begin else 0
                self.queue.append((passage, self.pool.submit(self.render, passage, self.voice, self.speed, offset)))
            if self.current:
                return
            if not self.queue:
                if self.exhausted:
                    mode = self.mode
                    self.stop()
                    self.finished.emit(mode)
                return
            passage, future = self.queue[0]
            if not future.done():
                return
            self.queue.popleft()
            audio = future.result()
            if not audio:
                return
            self.current = passage
            self.current_ms = self.resume_ms if (passage.page, passage.start) == self.begin else 0
            self.audible = False
            self.last_second = -1
            previous = self.buffer
            self.buffer = QBuffer(self)
            self.buffer.setData(QByteArray(audio))
            self.buffer.open(QIODevice.ReadOnly)
            self.media.setSourceDevice(self.buffer, QUrl('file:///passage.wav'))
            if previous:
                previous.deleteLater()
            self.media.play()
        except Exception as exc:
            self.error(str(exc))

    def media_status(self, media, status):
        if media is not self.media or not self.current:
            return
        if status == QMediaPlayer.BufferedMedia and self.state != 'paused':
            self.audible = True
            self.set_state('playing')
            self.heard.emit(self.current)
            self.save_position()
        elif status == QMediaPlayer.EndOfMedia:
            if self.mode == 'book' and self.audible:
                self.checkpoint.emit(self.current.page, self.current.end, 0)
            self.audible = False
            self.current = None
            self.set_state('preparing')

    def save_position(self, force=False):
        if self.mode == 'book' and self.current and self.media and self.audible:
            elapsed = self.current_ms + self.media.position()
            if force or elapsed // 1000 != self.last_second:
                self.last_second = elapsed // 1000
                self.checkpoint.emit(self.current.page, self.current.start, elapsed)

    def toggle(self):
        if self.state == 'paused':
            self.set_state('playing' if self.current else 'preparing')
            if self.current:
                self.media.play()
        elif self.state != 'idle':
            self.set_state('paused')
            self.media.pause()
            self.save_position(force=True)

    def error(self, message):
        self.stop()
        self.failed.emit(message or 'Playback failed.')

    def stop(self):
        self.save_position(force=True)
        self.audible = False
        self.timer.stop()
        for _, future in self.queue:
            future.cancel()
        self.queue.clear()
        media, self.media = self.media, None
        if media:
            media.stop()
            media.setSource(QUrl())
            media.deleteLater()
        if self.buffer:
            self.buffer.deleteLater()
            self.buffer = None
        self.current = None
        self.mode = None
        self.set_state('idle')

    def close(self):
        self.stop()
        self.pool.shutdown(wait=True, cancel_futures=True)
