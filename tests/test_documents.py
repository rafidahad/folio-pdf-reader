"""Word (.docx), Markdown (.md), plain text (.txt), and pasted chat parsing tests."""
from pathlib import Path
import tempfile
import unittest
import zipfile

from folio.book import Book
from folio.documents import clean_for_speech, format_badge, is_supported, looks_like_markdown, parse_paste_segments
from folio.export import export


def write_sample_docx(path):
    """Build a valid minimal Microsoft Word .docx package using only the standard library."""
    w = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    document_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="{w}">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>Listening Notes</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t>Audio learning helps you absorb </w:t></w:r>
      <w:r><w:rPr><w:b/></w:rPr><w:t>key concepts</w:t></w:r>
      <w:r><w:t> without eye strain.</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>First bullet point.</w:t></w:r>
    </w:p>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>Topic</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>Summary</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>'''
    styles_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{w}">
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>
</w:styles>'''
    core_xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Word Study Guide</dc:title>
</cp:coreProperties>'''
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('word/document.xml', document_xml)
        zf.writestr('word/styles.xml', styles_xml)
        zf.writestr('docProps/core.xml', core_xml)


class SilenceNarrator:
    rate = 22050

    def samples(self, text, speed):
        yield bytes(2 * self.rate // 8)


class DocumentFormatTests(unittest.TestCase):
    def test_supported_extensions_and_badges(self):
        for ext, badge in (('.pdf', 'PDF'), ('.docx', 'WORD'), ('.md', 'MD'), ('.markdown', 'MD'), ('.txt', 'TXT')):
            self.assertTrue(is_supported(f'notes{ext}'))
            self.assertEqual(format_badge(f'notes{ext}'), badge)
        self.assertFalse(is_supported('photo.png'))

    def test_word_docx_opens_extracts_toc_and_exports_audiobook(self):
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / 'study.docx'
            write_sample_docx(docx_path)
            book = Book(docx_path)
            try:
                self.assertEqual(book.format, 'WORD')
                self.assertFalse(book.is_pdf)
                self.assertEqual(book.title, 'Word Study Guide')
                self.assertTrue(any('Listening Notes' in heading for heading, _ in book.toc))
                spoken = ' '.join(p.text for p in book.layout(0).passages(0))
                self.assertIn('Audio learning helps you absorb key concepts without eye strain.', spoken)
                self.assertIn('First bullet point.', spoken)
                out = Path(tmp) / 'export'
                out.mkdir()
                export(SilenceNarrator(), book, 1.0, out, lambda p, n: None)
                self.assertTrue((out / 'book.m4b').is_file())
            finally:
                book.close()

    def test_markdown_file_renders_clean_narration_and_toc(self):
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / 'chapter.md'
            md_path.write_text(
                '# Deep Listening\n\n'
                'Read **important notes** from [the guide](https://example.org/guide).\n\n'
                '## Practice\n\n'
                '- [x] Review summary.\n'
                '- [ ] Listen again.\n',
                encoding='utf-8',
            )
            book = Book(md_path)
            try:
                self.assertEqual(book.format, 'MD')
                self.assertEqual(book.title, 'Deep Listening')
                headings = [h for h, _ in book.toc]
                self.assertIn('Deep Listening', headings)
                self.assertIn('Practice', headings)
                spoken = ' '.join(p.text for p in book.layout(0).passages(0))
                self.assertIn('Read important notes from the guide.', spoken)
                self.assertNotIn('https://example.org', spoken)
                self.assertIn('Done: Review summary.', spoken)
            finally:
                book.close()

    def test_plain_text_file_opens_and_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / 'memo.txt'
            txt_path.write_text('First paragraph here.\n\nSecond paragraph follows.', encoding='utf-8')
            book = Book(txt_path)
            try:
                self.assertEqual(book.format, 'TXT')
                spoken = [p.text for p in book.layout(0).passages(0)]
                self.assertEqual(spoken, ['First paragraph here.', 'Second paragraph follows.'])
            finally:
                book.close()

    def test_chat_transcript_parses_speakers_and_exact_spans(self):
        chat = (
            'Alice: Hello there! How is the study session?\n'
            'Bob: Going great. Listening makes **long chapters** effortless.\n'
            '[14:25] Alice: Glad to hear that.\n'
        )
        segments = parse_paste_segments(chat, chat_mode=True)
        self.assertEqual([(s.speaker, s.text) for s in segments], [
            ('Alice', 'Hello there!'),
            ('Alice', 'How is the study session?'),
            ('Bob', 'Going great.'),
            ('Bob', 'Listening makes long chapters effortless.'),
            ('Alice', 'Glad to hear that.'),
        ])
        for seg in segments:
            self.assertGreater(seg.end, seg.start)
            self.assertTrue(chat[seg.start:seg.end].strip())

    def test_non_speaker_labels_stay_regular_prose(self):
        prose = 'Note: Check [the docs](https://example.org) before starting.'
        segments = parse_paste_segments(prose, chat_mode=True)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].speaker, '')
        self.assertEqual(segments[0].text, 'Note: Check the docs before starting.')
        self.assertEqual(clean_for_speech('Visit https://example.org/a/b'), 'Visit example.org/a/b')

    def test_cleanup_removes_stars_braces_brackets_pipes_and_backtick_links(self):
        messy = (
            '* **SimpliDigify:** Do **not** use *stars*, `code`, {braces}, [brackets], '
            'or `[github.com/user](https://github.com/user)` | --- |'
        )
        cleaned = clean_for_speech(messy)
        for forbidden in ('*', '{', '}', '[', ']', '|', '`', '---', 'https://'):
            self.assertNotIn(forbidden, cleaned)
        self.assertIn('SimpliDigify:', cleaned)
        self.assertIn('github.com/user', cleaned)

    def test_smart_markdown_table_reads_row_by_row_with_headers_and_no_false_speakers(self):
        md_guide = (
            '## 1. Global Remote Standards\n\n'
            '---\n\n'
            '| Element | What Kills Applications | Engineering Standard |\n'
            '| --- | --- | --- |\n'
            '| **Length & Layout** | 2-3 pages, icons | **Strictly 1 page**, clean PDF |\n'
            '| **Links** | Blue *"Click Here"* | `[github.com/user](https://github.com/user)` |\n\n'
            '## 2. Positioning\n\n'
            '* **SimpliDigify (35% Equity / CTO):** Do **not** put `Co-Founder` at the top.\n'
        )
        self.assertTrue(looks_like_markdown(md_guide))
        segments = parse_paste_segments(md_guide, chat_mode=True, clean_markdown=True)
        # Markdown guide must NOT be misdetected as multi-speaker chat.
        self.assertTrue(all(s.speaker == '' for s in segments))
        texts = [s.text for s in segments]
        # Divider line must never be spoken; table rows pair headers with cell values.
        self.assertFalse(any('---' in t or '|' in t or '*' in t for t in texts))
        row1 = next(t for t in texts if 'Length & Layout' in t)
        self.assertIn('What Kills Applications: 2-3 pages, icons', row1)
        self.assertIn('Engineering Standard: Strictly 1 page, clean PDF', row1)
        row2 = next(t for t in texts if 'Links.' in t)
        self.assertIn('github.com/user', row2)
        self.assertNotIn('https://', row2)

    def test_bangla_markdown_and_paste_preserve_unicode_and_split_on_dari(self):
        md_text = (
            '# বাংলাদেশের নদীমাতৃক প্রকৃতি\n\n'
            'ঢাকা বাংলাদেশের রাজধানী। পদ্মা, মেঘনা ও যমুনা আমাদের প্রধান নদী।\n\n'
            'আপনি কি অফলাইন অডিও বই শুনতে ভালোবাসেন? দারুণ!\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / 'bangla.md'
            md_path.write_text(md_text, encoding='utf-8')
            book = Book(md_path)
            try:
                passages = [p.text for p in book.layout(0).passages(0)]
                self.assertEqual(passages, [
                    'বাংলাদেশের নদীমাতৃক প্রকৃতি',
                    'ঢাকা বাংলাদেশের রাজধানী।',
                    'পদ্মা, মেঘনা ও যমুনা আমাদের প্রধান নদী।',
                    'আপনি কি অফলাইন অডিও বই শুনতে ভালোবাসেন?',
                    'দারুণ!',
                ])
            finally:
                book.close()

        segs = parse_paste_segments(md_text, chat_mode=True, clean_markdown=True)
        self.assertEqual([s.text for s in segs], [
            'বাংলাদেশের নদীমাতৃক প্রকৃতি',
            'ঢাকা বাংলাদেশের রাজধানী।',
            'পদ্মা, মেঘনা ও যমুনা আমাদের প্রধান নদী।',
            'আপনি কি অফলাইন অডিও বই শুনতে ভালোবাসেন?',
            'দারুণ!',
        ])


if __name__ == '__main__':
    unittest.main()
