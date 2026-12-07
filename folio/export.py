"""An isolated export process. Encodes on disk while the reader remains usable."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import threading

from .book import Book, recognize
from .runtime import hidden_window
from .voice import Narrator


def escape(value):
    return ''.join('\\'+c if c in '\\;=#\n' else c for c in value)


def watch(commands, stop):
    """A line on the command stream, or its closure, stops the export."""
    commands.readline()
    stop()


def export(narrator, book, speed, folder, progress, commands=None):
    """Encode the book into folder/book.m4b, stopping as soon as commands receives a line or closes."""
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    marks = {}
    for title, page in book.toc:
        marks.setdefault(page, title)
    chapters = []
    samples = 0
    audio = folder / 'audio.m4a'
    common = [exe, '-v', 'error', '-nostdin', '-y']
    encoder = subprocess.Popen(common + ['-f', 's16le', '-ar', str(narrator.rate), '-ac', '1',
        '-i', 'pipe:0', '-c:a', 'aac', '-b:a', '64k', str(audio)], stdin=subprocess.PIPE,
        creationflags=hidden_window())
    cancelled = threading.Event()

    def stop():
        cancelled.set()
        # Release the audio file at once, even while a passage is still being synthesized.
        if encoder.poll() is None:
            encoder.kill()

    if commands is not None:
        threading.Thread(target=watch, args=(commands, stop), daemon=True).start()

    def check_cancelled():
        if cancelled.is_set():
            raise InterruptedError('Export cancelled.')

    def stop_encoder():
        # Leave no encoder behind: it would keep the reader's temporary folder in use.
        if encoder.poll() is None:
            encoder.kill()
        encoder.wait()
        try:
            encoder.stdin.close()
        except OSError:  # Windows reports a dead pipe instead of a broken one
            pass

    try:
        for page in range(len(book.doc)):
            check_cancelled()
            progress(page+1, len(book.doc))
            layout = book.layout(page)
            if not layout.text.strip() and book.is_pdf:
                layout = recognize(book.path, book.password, page)
            if not marks or page in marks or page == 0:
                title = marks.get(page, f'Page {page+1}')
                if chapters and chapters[-1][0] == samples:
                    chapters.pop()
                chapters.append((samples, title))
            for passage in layout.passages(page):
                check_cancelled()
                for pcm in narrator.samples(passage.text, speed):
                    try:
                        encoder.stdin.write(pcm)
                    except OSError as exc:
                        check_cancelled()
                        raise RuntimeError('The audio encoder could not finish.') from exc
                    samples += len(pcm)//2
        try:
            encoder.stdin.close()
        except OSError:  # Windows reports a dead pipe instead of a broken one
            pass
        if encoder.wait():
            raise RuntimeError('The audio encoder could not finish.')
    finally:
        stop_encoder()
    if not samples:
        raise ValueError('No readable text was found in this PDF.')
    meta = [';FFMETADATA1', 'title='+escape(book.title)]
    for i, (start, title) in enumerate(chapters):
        end = chapters[i+1][0] if i+1 < len(chapters) else samples
        if end > start:
            meta.extend(['[CHAPTER]', f'TIMEBASE=1/{narrator.rate}', f'START={start}',
                         f'END={end}', 'title='+escape(title)])
    metadata = folder / 'chapters.txt'
    metadata.write_text('\n'.join(meta)+'\n', encoding='utf-8')
    subprocess.run(common + ['-i', str(audio), '-i', str(metadata), '-map', '0:a',
        '-map_metadata', '1', '-map_chapters', '1', '-c', 'copy', '-f', 'mp4',
        str(folder / 'book.m4b')], check=True, creationflags=hidden_window())


def main():
    args = json.loads(sys.stdin.readline())
    def cancel(*_):
        raise InterruptedError('Export cancelled.')
    signal.signal(signal.SIGTERM, cancel)
    book = Book(args['path'], args['password'])
    try:
        # The reader keeps stdin open as the cancel channel, so no signal is needed.
        export(Narrator(args['voice']), book, args['speed'], Path(args['folder']),
               lambda p, n: print(f'{p}/{n}', flush=True), sys.stdin)
    finally:
        book.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
