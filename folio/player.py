from collections import deque
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import wave

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

from .book import Passage
from .runtime import reclaim_memory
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
        self.low_ram = False
        self.max_lookahead = 2
        self.idle_unload_secs = 180
        self.output = None
        self.volume = .85
        self.media = None
        self.buffer = None
        self.queue = deque()
        self.current = None
        self.audible = False
        self.state = 'idle'
        self.mode = None
        self.segments = []
        self.segment_index = 0
        self.segment_voices = {}
        self.timer = QTimer(self, interval=35)
        self.timer.timeout.connect(self.pump)
        self.idle_timer = QTimer(self, singleShot=True)
        self.idle_timer.timeout.connect(self.unload_narrator)

    def configure_memory(self, low_ram=False, idle_unload_secs=180):
        changed = (bool(low_ram) != self.low_ram)
        self.low_ram = bool(low_ram)
        self.max_lookahead = 1 if self.low_ram else 2
        self.idle_unload_secs = max(0, int(idle_unload_secs))
        if changed and self.state == 'idle':
            self.unload_narrator()
        elif self.state == 'idle':
            self._schedule_idle_unload()

    def _schedule_idle_unload(self):
        self.idle_timer.stop()
        if self.idle_unload_secs > 0 and self.narrator is not None and self.state == 'idle':
            self.idle_timer.start(self.idle_unload_secs * 1000)

    def _release_narrator_worker(self):
        if self.narrator is not None:
            self.narrator = None
            self.loaded_voice = None
            reclaim_memory()

    def unload_narrator(self):
        """Release the ONNX voice session when idle to return ~350+ MiB to the OS."""
        self.idle_timer.stop()
        if self.state == 'idle' and self.narrator is not None:
            self.pool.submit(self._release_narrator_worker)

    def set_state(self, value):
        self.state = value
        self.changed.emit(value)
        if value == 'idle':
            self._schedule_idle_unload()
        else:
            self.idle_timer.stop()

    def _init_media(self):
        if QMediaDevices.defaultAudioOutput().isNull():
            self.failed.emit('Connect an audio output and try again. Audiobook export is available offline.')
            return False
        if self.output is None:
            self.output = QAudioOutput(self)
            self.output.setVolume(self.volume)
        media = self.media = QMediaPlayer(self)
        media.setAudioOutput(self.output)
        media.mediaStatusChanged.connect(lambda status: self.media_status(media, status))
        media.positionChanged.connect(lambda _: self.save_position() if media is self.media else None)
        media.errorOccurred.connect(lambda _err, msg: self.error(msg) if self.media is media else None)
        return True

    def start(self, mode, start, end, voice, speed, elapsed_ms=0):
        self.stop()
        self.mode, self.cursor, self.end = mode, start, end
        self.begin = start
        self.segments = []
        self.segment_index = 0
        self.segment_voices = {}
        self.voice, self.speed = voice, speed
        self.resume_ms = elapsed_ms
        self.exhausted = False
        if not self._init_media():
            return
        self.set_state('preparing')
        self.timer.start()
        self.pump()

    def start_segments(self, segments, voice, speed, speaker_voices=None, start_index=0):
        """Narrate pasted text or a chat transcript with optional per-speaker voices."""
        self.stop()
        self.mode = 'paste'
        self.segments = list(segments)
        self.segment_index = max(0, min(start_index, len(self.segments)))
        self.segment_voices = dict(speaker_voices or {})
        self.begin = (-1, self.segment_index)
        self.cursor = (-1, self.segment_index)
        self.end = (-1, len(self.segments))
        self.voice, self.speed = voice, speed
        self.resume_ms = 0
        self.exhausted = self.segment_index >= len(self.segments)
        if not self._init_media():
            return
        self.set_state('preparing')
        self.timer.start()
        self.pump()

    def set_volume(self, volume):
        self.volume = volume
        if self.output:
            self.output.setVolume(volume)

    def render(self, passage, voice, speed, elapsed_ms=0):
        if voice != self.loaded_voice or (self.narrator and self.narrator.low_ram != self.low_ram):
            # Reuse the loaded Kokoro ONNX session when switching between Kokoro speakers.
            if (self.narrator is not None and self.narrator.is_kokoro
                    and self.narrator.low_ram == self.low_ram
                    and str(voice).startswith('kokoro:')):
                self.narrator.switch_kokoro(voice)
                self.loaded_voice = voice
            else:
                # Drop the previous model before loading the next so two sessions never coexist.
                self.narrator = None
                self.loaded_voice = None
                reclaim_memory()
                self.narrator = Narrator(voice, low_ram=self.low_ram)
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
        if self.mode == 'paste':
            if self.segment_index >= len(self.segments):
                self.exhausted = True
                return None, self.voice
            seg = self.segments[self.segment_index]
            self.segment_index += 1
            self.cursor = (-1, self.segment_index)
            voice = self.segment_voices.get(seg.speaker, self.voice) if seg.speaker else self.voice
            return Passage(-1, seg.start, seg.end, seg.text), voice

        page, start = self.cursor
        last_page, last_offset = self.end
        while page <= last_page:
            layout = self.get_layout(page)
            if layout is None:
                return None, self.voice
            end = last_offset if page == last_page else None
            passage = next(layout.passages(page, start, end), None)
            if passage:
                self.cursor = (page, passage.end)
                return passage, self.voice
            page, start = page + 1, 0
            self.cursor = page, start
        self.exhausted = True
        return None, self.voice

    def pump(self):
        if self.state in ('idle', 'paused'):
            return
        try:
            while len(self.queue) < self.max_lookahead and not self.exhausted:
                passage, voice = self.next_passage()
                if passage is None:
                    break
                offset = self.resume_ms if (passage.page, passage.start) == self.begin else 0
                self.queue.append((passage, self.pool.submit(self.render, passage, voice, self.speed, offset)))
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
                previous.close()
                previous.setData(QByteArray())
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
            self.buffer.close()
            self.buffer.setData(QByteArray())
            self.buffer.deleteLater()
            self.buffer = None
        self.current = None
        self.mode = None
        if self.state != 'idle':
            self.set_state('idle')

    def close(self):
        self.idle_timer.stop()
        self.stop()
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.narrator = None
        self.loaded_voice = None
        reclaim_memory()
