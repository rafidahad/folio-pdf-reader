"""An isolated export process. Encodes on disk while the reader remains usable."""
import json
from pathlib import Path
import signal
import subprocess
import sys

from .book import Book, recognize
from .voice import Narrator


def escape(value):
    return ''.join('\\'+c if c in '\\;=#\n' else c for c in value)


def export(book, voice_path, speed, folder, progress):
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    narrator = Narrator(voice_path)
    marks = {}
    for title, page in book.toc:
        marks.setdefault(page, title)
    chapters = []
    samples = 0
    audio = folder / 'audio.m4a'
    common = [exe, '-v', 'error', '-nostdin', '-y']
    encoder = subprocess.Popen(common + ['-f', 's16le', '-ar', str(narrator.rate), '-ac', '1',
        '-i', 'pipe:0', '-c:a', 'aac', '-b:a', '64k', str(audio)], stdin=subprocess.PIPE)
    try:
        for page in range(len(book.doc)):
            progress(page+1, len(book.doc))
            layout = book.layout(page)
            if not layout.text.strip():
                layout = recognize(book.path, book.password, page)
            if not marks or page in marks or page == 0:
                title = marks.get(page, f'Page {page+1}')
                if chapters and chapters[-1][0] == samples:
                    chapters.pop()
                chapters.append((samples, title))
            for passage in layout.passages(page):
                for pcm in narrator.samples(passage.text, speed):
                    encoder.stdin.write(pcm)
                    samples += len(pcm)//2
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('The audio encoder could not finish.')
    finally:
        if encoder.poll() is None:
            encoder.kill()
            encoder.wait()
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
        str(folder / 'book.m4b')], check=True)


def main():
    args = json.loads(sys.stdin.readline())
    def cancel(*_):
        raise InterruptedError('Export cancelled.')
    signal.signal(signal.SIGTERM, cancel)
    book = Book(args['path'], args['password'])
    try:
        export(book, args['voice'], args['speed'], Path(args['folder']),
               lambda p, n: print(f'{p}/{n}', flush=True))
    finally:
        book.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
