import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf

from folio.book import Book, PasswordRequired, layout_for


class ReadingTests(unittest.TestCase):
    def setUp(self):
        self.doc = pdf.open()
        self.page = self.doc.new_page(width=400, height=500)
        self.addCleanup(self.doc.close)

    def test_selection_clips_first_and_last_sentences(self):
        self.page.insert_text((30,40), 'The first sentence. Here is the second.')
        layout = layout_for(self.page)
        start = layout.text.index('first')
        end = layout.text.index('second')
        span = list(layout.passages(0,start,end))
        self.assertEqual([p.text for p in span], ['first sentence.', 'Here is the'])
        self.assertEqual((span[0].start,span[-1].end), (start,end-1))

    def test_english_titles_stay_with_the_name(self):
        self.page.insert_text((30,40), 'Dr. Chen met Prof. Shaw. They spoke.')
        layout = layout_for(self.page)
        self.assertEqual([p.text for p in layout.passages(0)],
                         ['Dr. Chen met Prof. Shaw.', 'They spoke.'])

    def test_tex_line_blocks_make_one_spoken_sentence(self):
        # Widely spaced typeset lines can each arrive as a distinct PDF block.
        lines = ['First point. Track-', 'ing changes across a long run can',
                 'help explain the result [2]. Next point.']
        for i, line in enumerate(lines):
            self.page.insert_text((30, 45 + i * 19), line, fontsize=10)
        self.assertEqual(len(self.page.get_text('blocks')), 3)
        layout = layout_for(self.page)
        passages = list(layout.passages(0))
        self.assertEqual([p.text for p in passages], [
            'First point.', 'Tracking changes across a long run can help explain the result [2].',
            'Next point.'])
        sentence = passages[1]
        self.assertEqual(len(list(layout.rectangles(sentence.start, sentence.end))), 3)
        self.assertEqual(next(layout.passages(0, passages[0].end)), sentence)
        partial = list(layout.passages(0, layout.text.index('changes'), layout.text.index('result')))
        self.assertEqual([p.text for p in partial], ['changes across a long run can help explain the'])

    def test_paragraph_heading_and_list_boundaries(self):
        for text, y, font in [('Observations', 40, 'hebo'), ('Measure the signal', 59, 'helv'),
                               ('1. Check the sensor', 78, 'helv'), ('Separate paragraph', 110, 'helv')]:
            self.page.insert_text((30, y), text, fontsize=10, fontname=font)
        self.assertEqual([p.text for p in layout_for(self.page).passages(0)],
                         ['Observations', 'Measure the signal', '1.', 'Check the sensor', 'Separate paragraph'])

    def test_long_sentence_is_one_highlight_and_one_passage(self):
        line = 'The data from the sensor and the reference measurement'
        rows = [line] * 10 + ['agree with Fig. 2.']
        for i, text in enumerate(rows):
            self.page.insert_text((30, 45 + i * 19), text, fontsize=10)
        layout = layout_for(self.page)
        passages = list(layout.passages(0))
        self.assertEqual([p.text for p in passages], [' '.join(rows)])
        self.assertEqual(len(list(layout.rectangles(passages[0].start, passages[0].end))), len(rows))

    def test_rotated_hit_testing_uses_printed_direction(self):
        self.page.insert_text((20,40), 'Every letter stays selectable.')
        for angle in (0,90,180,270):
            with self.subTest(rotation=angle):
                self.page.set_rotation(angle)
                layout = layout_for(self.page)
                rect = pdf.Rect(layout.boxes[8])
                direction = layout.lines[0][3]
                x = (rect.x0+rect.x1)/2 - .1*direction[0]
                y = (rect.y0+rect.y1)/2 - .1*direction[1]
                self.assertEqual(layout.offset_at(x,y),8)

    def test_columns_read_top_to_bottom(self):
        for text,x,y in [('Left top.',20,30),('Right top.',220,30),
                         ('Left bottom.',20,90),('Right bottom.',220,90)]:
            self.page.insert_text((x,y),text)
        passages = layout_for(self.page).passages(0)
        self.assertEqual([p.text for p in passages],
                         ['Left top.', 'Left bottom.', 'Right top.', 'Right bottom.'])

    def test_password_prompt_only_for_encrypted_files(self):
        self.page.insert_text((30,40), 'Private book.')
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'book.pdf'
            self.doc.save(file,encryption=pdf.PDF_ENCRYPT_AES_256,owner_pw='owner',user_pw='read')
            with self.assertRaises(PasswordRequired):
                Book(file)
            book = Book(file,'read')
            try:
                self.assertIn('Private book.',book.layout(0).text)
            finally:
                book.close()


if __name__ == '__main__':
    unittest.main()
