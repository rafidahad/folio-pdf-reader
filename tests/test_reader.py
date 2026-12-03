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
