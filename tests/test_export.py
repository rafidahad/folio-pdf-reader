import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import pymupdf as pdf

from folio.book import Book
from folio.export import export
from folio.runtime import ROOT, hidden_window

# A narration stand-in for tests: a pause, then a short stretch of silence per passage.
class Silence:
    rate = 22050

    def __init__(self, pause=.05):
        self.pause = pause

    def samples(self, text, speed):
        time.sleep(self.pause)
        yield bytes(2 * self.rate // 4)


STUB = """
import time
import folio.export as worker

class Slow:
    rate = 22050
    def samples(self, text, speed):
        time.sleep(.4)
        yield bytes(2 * self.rate)

worker.Narrator = lambda voice: Slow()
worker.main()
"""


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.pdf = self.folder/'book.pdf'
        with pdf.open() as doc:
            for n in range(6):
                doc.new_page().insert_text((20,50),f'Page {n+1}. Another sentence.')
            doc.set_toc([[1,'Chapter one',1],[1,'Chapter two',4]])
            doc.save(self.pdf)
        self.book = Book(self.pdf)
        self.addCleanup(self.book.close)
        self.out = self.folder/'out'
        self.out.mkdir()

    def args(self):
        return dict(path=str(self.pdf),password='',voice='unused',speed=1.,folder=str(self.out))

    def test_export_writes_a_chaptered_audiobook(self):
        export(Silence(),self.book,1.,self.out,lambda *_: None)
        import imageio_ffmpeg
        book = self.out/'book.m4b'
        self.assertGreater(book.stat().st_size,1000)
        probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-i',str(book)],
                               capture_output=True,creationflags=hidden_window())
        self.assertIn('Chapter #0:1',probe.stderr.decode(errors='replace'))

    def test_closed_command_channel_cancels_the_export(self):
        reader, writer = os.pipe()
        commands = os.fdopen(reader)
        os.close(writer)  # the reader has quit
        try:
            with self.assertRaises(InterruptedError):
                export(Silence(.3),self.book,1.,self.out,lambda *_: None,commands)
        finally:
            commands.close()
        shutil.rmtree(self.out)  # only possible once the encoder has let go of its files
        self.assertFalse(self.out.exists())

    def test_stop_arriving_with_the_start_line_is_still_seen(self):
        # A reader that quits right after starting an export sends both lines at once.
        reader, writer = os.pipe()
        commands = os.fdopen(reader)
        os.write(writer,b'start\nstop\n')
        self.assertEqual(commands.readline(),'start\n')  # read the way main() reads the job
        if sys.platform != 'win32':  # Windows cannot select a pipe
            self.assertFalse(select.select([reader],[],[],0)[0])  # the buffered stream now holds the stop
        try:
            with self.assertRaises(InterruptedError):
                export(Silence(.3),self.book,1.,self.out,lambda *_: None,commands)
        finally:
            commands.close()
            os.close(writer)
        shutil.rmtree(self.out)
        self.assertFalse(self.out.exists())

    def test_encoder_failure_is_reported_clearly(self):
        (self.out/'audio.m4a').mkdir()  # the encoder cannot open its output
        with self.assertRaises(RuntimeError) as failed:
            export(Silence(),self.book,1.,self.out,lambda *_: None)
        self.assertEqual(str(failed.exception),'The audio encoder could not finish.')

    def test_worker_stops_on_request_and_releases_its_encoder(self):
        job = subprocess.Popen([sys.executable,'-c',STUB],cwd=ROOT,stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            job.stdin.write((json.dumps(self.args())+'\n').encode())
            job.stdin.flush()
            self.assertEqual(job.stdout.readline().decode().strip(),'1/6')  # the export is under way
            job.stdin.write(b'stop\n')
            job.stdin.flush()
            self.assertEqual(job.wait(timeout=60),1)
            self.assertIn(b'Export cancelled.',job.stderr.read())
        finally:
            for stream in (job.stdin,job.stdout,job.stderr):
                stream.close()
            if job.poll() is None:
                job.kill()
                job.wait()
        shutil.rmtree(self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
