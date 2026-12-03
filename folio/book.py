"""PDF text, selection offsets, and speech share the same page coordinate system."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import pymupdf as pdf


@dataclass(frozen=True)
class Passage:
    page: int
    start: int
    end: int
    text: str


@dataclass
class Layout:
    text: str
    boxes: list
    lines: list  # (start offset, end offset, rectangle, writing direction)

    def offset_at(self, x, y):
        if not self.lines:
            return None
        def distance(rect):
            x0, y0, x1, y1 = rect
            return max(x0-x, 0, x-x1)**2 + max(y0-y, 0, y-y1)**2
        start, end, _, (dx, dy) = min(self.lines, key=lambda line: distance(line[2]))
        for i in range(start, end):
            box = self.boxes[i]
            cx, cy = (box[0] + box[2])/2, (box[1] + box[3])/2
            if (x-cx)*dx + (y-cy)*dy < 0:
                return i
        return end

    def rectangles(self, lo, hi):
        for start, end, _, _ in self.lines:
            a, b = max(start, lo), min(end, hi)
            if a < b:
                rect = pdf.Rect(self.boxes[a])
                for box in self.boxes[a+1:b]:
                    rect |= pdf.Rect(box)
                yield rect

    def passages(self, page, start=0, end=None):
        end = len(self.text) if end is None else end
        chunk = self.text[start:end]
        # Paragraph breaks and sentence boundaries retain offsets in the source.
        # A title and the name following it should be spoken in one breath.
        titles = {match.end() for match in re.finditer(
            r"\b(?:Dr|Mr|Mrs|Ms|Prof|Rev)\.(?=\s+\w)", chunk, flags=re.IGNORECASE)}
        boundaries = [m.end() for m in re.finditer(r'(?:[.!?。！？]+[”’"\')]*)(?=\s|$)|\n\n+', chunk) if m.end() not in titles]
        pos = 0
        for stop in [*boundaries, len(chunk)]:
            while pos < stop:
                limit = min(pos + 480, stop)
                if limit < stop:
                    gap = chunk.rfind(' ', pos + 1, limit)
                    if gap > pos:
                        limit = gap + 1
                a, b = pos, limit
                while a < b and chunk[a].isspace():
                    a += 1
                while b > a and chunk[b-1].isspace():
                    b -= 1
                spoken = re.sub(r'(?<=\w)[-\u00ad]\n(?=\w)', '', chunk[a:b])
                spoken = ' '.join(spoken.replace('\u00ad', '').split())
                if spoken and any(c.isalnum() for c in spoken):
                    yield Passage(page, start+a, start+b, spoken)
                pos = limit


def reading_order(blocks, width):
    """Read down adjacent columns between full-width headings or paragraphs."""
    mid = width / 2
    columns = []
    for block in blocks:
        # A PDF producer can place two side-by-side lines in a single block.
        left = [line for line in block['lines'] if line['bbox'][2] <= mid]
        right = [line for line in block['lines'] if line['bbox'][0] >= mid]
        if left and right and len(left) + len(right) == len(block['lines']):
            for lines in (left, right):
                bounds = pdf.Rect(lines[0]['bbox'])
                for line in lines[1:]:
                    bounds |= pdf.Rect(line['bbox'])
                columns.append({'bbox': tuple(bounds), 'lines': lines})
        else:
            columns.append(block)
    ordered = sorted(columns, key=lambda b: (round(b['bbox'][1], 1), b['bbox'][0]))
    result, band = [], []
    def flush():
        left = [b for b in band if b['bbox'][2] <= mid + 6]
        right = [b for b in band if b['bbox'][0] >= mid - 6 and b not in left]
        overlap = any(min(l['bbox'][3], r['bbox'][3]) > max(l['bbox'][1], r['bbox'][1])
                      for l in left for r in right)
        result.extend(left + right if overlap and len(left)+len(right) == len(band) else band)
        band.clear()
    for block in ordered:
        x0, _, x1, _ = block['bbox']
        if x0 < mid-6 and x1 > mid+6:
            flush()
            result.append(block)
        else:
            band.append(block)
    flush()
    return result


def layout_for(page, textpage=None):
    raw = page.get_text('rawdict', flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES,
                        textpage=textpage)
    blocks = reading_order([b for b in raw['blocks'] if b['type'] == 0], raw['width'])
    chars, boxes, lines = [], [], []
    rotation = page.rotation_matrix
    for block in blocks:
        if chars:
            chars.append('\n')
            boxes.append(None)
        for line in block['lines']:
            start = len(chars)
            for span in line['spans']:
                for char in span['chars']:
                    box = tuple(pdf.Rect(char['bbox']) * rotation)
                    for c in char['c']:
                        chars.append(c)
                        boxes.append(box)
            if len(chars) > start:
                dx, dy = line['dir']
                direction = (dx*rotation.a + dy*rotation.c, dx*rotation.b + dy*rotation.d)
                lines.append((start, len(chars), tuple(pdf.Rect(line['bbox']) * rotation), direction))
                chars.append('\n')
                boxes.append(None)
    return Layout(''.join(chars), boxes, lines)


def recognize(path, password, index):
    with pdf.open(path) as doc:
        if doc.needs_pass:
            doc.authenticate(password)
        page = doc[index]
        recognized = page.get_textpage_ocr(language='eng', dpi=220, full=True,
                                           tessdata=str(Path(__file__).resolve().parent.parent / 'ocr'))
        return layout_for(page, recognized)


class PasswordRequired(ValueError):
    pass


class Book:
    def __init__(self, path, password=''):
        self.path = Path(path).resolve()
        self.doc = pdf.open(self.path)
        if self.doc.needs_pass and not self.doc.authenticate(password):
            self.doc.close()
            raise PasswordRequired('This PDF requires a password.')
        if not self.doc.page_count:
            self.doc.close()
            raise ValueError('This PDF has no pages.')
        self.password = password
        self.cached = lru_cache(maxsize=20)(lambda n: layout_for(self.doc[n]))
        self.ocr = {}
        self.toc = [(title, page-1) for _, title, page in self.doc.get_toc()
                    if 1 <= page <= len(self.doc)]
        self.title = (self.doc.metadata or {}).get('title') or self.path.stem

    def layout(self, index):
        return self.ocr[index] if index in self.ocr else self.cached(index)

    def close(self):
        self.cached.cache_clear()
        self.doc.close()
