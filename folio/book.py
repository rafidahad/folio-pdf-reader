"""PDF text, selection offsets, and speech share the same page coordinate system."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import pymupdf as pdf

from .documents import format_badge, render_document
from .runtime import ROOT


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
        # Keep names and academic references attached to their abbreviations.
        abbreviations = {match.end() for match in re.finditer(
            r"\b(?:Dr|Mr|Mrs|Ms|Prof|Rev|Figs?|Eqs?|Refs?|Secs?|i\.e|e\.g)\.(?=\s+\w)", chunk, flags=re.IGNORECASE)}
        boundaries = [m.end() for m in re.finditer(r'(?:[.!?।॥。！？]+[”’"\')]*)(?=\s|$)|\n\n+', chunk) if m.end() not in abbreviations]
        pos = 0
        for stop in [*boundaries, len(chunk)]:
            a, b = pos, stop
            pos = stop
            while a < b and chunk[a].isspace():
                a += 1
            while b > a and chunk[b-1].isspace():
                b -= 1
            spoken = re.sub(r'(?<=\w)[-\u00ad][ \t]*\n[ \t]*(?=\w)', '', chunk[a:b])
            spoken = ' '.join(spoken.replace('\u00ad', '').split())
            if spoken and any(c.isalnum() for c in spoken):
                yield Passage(page, start+a, start+b, spoken)


def wrapped_block(previous, current):
    """Recognize adjacent horizontal prose lines emitted as separate PDF blocks."""
    if previous['dir'] != (1, 0) or current['dir'] != (1, 0):
        return False
    a = max(previous['spans'], key=lambda span: len(span['chars']))
    b = max(current['spans'], key=lambda span: len(span['chars']))
    em = a['size']
    baseline_step = b['origin'][1] - a['origin'][1]
    if (abs(b['size'] - em) > .12 * em or (a['flags'] ^ b['flags']) & pdf.TEXT_FONT_BOLD
            or not .65 * em <= baseline_step <= 2.05 * em):
        return False
    x0, _, x1, _ = previous['bbox']
    left, _, right, _ = current['bbox']
    # Allow the first line of a paragraph to outdent onto its continuation.
    # A new indent, column jump, or short standalone heading starts a new block.
    if not -3 * em <= left - x0 <= .7 * em:
        return False
    if x1 - x0 < .6 * (right - left):
        tail = ''.join(char['c'] for span in previous['spans'] for char in span['chars'])
        if not tail.rstrip().endswith(('-', '\u00ad')):
            return False
    lead = ''.join(char['c'] for span in current['spans'] for char in span['chars'])[:20]
    return not re.match(r'^\s*(?:[•‣▪]|[-–—]|\(?\d+[.)])\s+', lead)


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
    previous = None
    for block in blocks:
        text_lines = [line for line in block['lines'] if any(span['chars'] for span in line['spans'])]
        if not text_lines:
            continue
        if previous is not None:
            # Keep one placeholder per original separator so existing bookmarks
            # and the printed character rectangles retain their original offsets.
            chars.append(' ' if wrapped_block(previous, text_lines[0]) else '\n')
            boxes.append(None)
        previous = text_lines[-1]
        for line in text_lines:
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
                                           tessdata=str(ROOT / 'ocr'))
        return layout_for(page, recognized)


class PasswordRequired(ValueError):
    pass


def _visual_lines_in_rect(raw_bboxes, rect):
    """Merge fragmented MuPDF glyph-line boxes inside a block rect into true visual lines."""
    bx0, by0, bx1, by1 = rect
    hits = []
    for x0, y0, x1, y1 in raw_bboxes:
        cy = (y0 + y1) / 2.0
        if by0 - 3.0 <= cy <= by1 + 3.0 and x1 >= bx0 - 4.0 and x0 <= bx1 + 4.0:
            hits.append((x0, y0, x1, y1))
    if hits:
        hits.sort(key=lambda b: ((b[1] + b[3]) / 2.0, b[0]))
        rows = []
        for x0, y0, x1, y1 in hits:
            cy = (y0 + y1) / 2.0
            h = max(1.0, y1 - y0)
            placed = False
            for row in rows:
                rcy = (row[1] + row[3]) / 2.0
                rh = max(1.0, row[3] - row[1])
                if abs(cy - rcy) <= max(3.5, 0.45 * max(h, rh)):
                    row[0] = min(row[0], x0)
                    row[1] = min(row[1], y0)
                    row[2] = max(row[2], x1)
                    row[3] = max(row[3], y1)
                    placed = True
                    break
            if not placed:
                rows.append([x0, y0, x1, y1])
        rows.sort(key=lambda r: r[1])
        return [tuple(r) for r in rows]

    # Fallback when PDF spans are unavailable: slice block vertically into approximate lines.
    height = max(1.0, by1 - by0)
    count = max(1, round(height / 17.5))
    step = height / count
    return [(bx0, by0 + i * step, bx1, by0 + (i + 1) * step) for i in range(count)]


def _distribute_text_to_lines(text, line_rects):
    """Split block text across its visual lines proportionally by line width at word boundaries."""
    if len(line_rects) <= 1 or not text:
        return [(text, line_rects[0])]
    widths = [max(1.0, r[2] - r[0]) for r in line_rects]
    total_w = sum(widths)
    total_len = len(text)
    result = []
    pos = 0
    cum_w = 0.0
    last_idx = len(line_rects) - 1
    for idx, rect in enumerate(line_rects):
        if idx == last_idx:
            seg = text[pos:].strip()
            if seg:
                result.append((seg, rect))
            break
        cum_w += widths[idx]
        target = min(total_len, max(pos + 1, round(total_len * cum_w / total_w)))
        if target >= total_len:
            seg = text[pos:].strip()
            if seg:
                result.append((seg, rect))
            pos = total_len
            break
        # Snap split point to the nearest word boundary around target.
        left_sp = text.rfind(' ', pos + 1, min(total_len, target + 8))
        right_sp = text.find(' ', max(pos + 1, target - 6))
        candidates = [p for p in (left_sp, right_sp) if pos < p < total_len]
        cut = min(candidates, key=lambda p: abs(p - target)) if candidates else target
        seg = text[pos:cut].strip()
        if seg:
            result.append((seg, rect))
        pos = cut
        while pos < total_len and text[pos] == ' ':
            pos += 1
    return result or [(text, line_rects[0])]


def _layouts_from_blocks(doc, page_blocks):
    """Build lossless Unicode Layouts with line- and char-level boxes (for Indic/Bangla docs)."""
    layouts = {}
    for page_idx, blocks in page_blocks.items():
        raw_bboxes = []
        if 0 <= page_idx < len(doc):
            try:
                raw = doc[page_idx].get_text(
                    'dict', flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES
                )
                for blk in raw.get('blocks', ()):
                    if blk.get('type') == 0:
                        for ln in blk.get('lines', ()):
                            raw_bboxes.append(tuple(ln['bbox']))
            except Exception:
                pass

        chars, boxes, lines = [], [], []
        for idx, (text, rect) in enumerate(blocks):
            clean = ' '.join(text.split())
            if not clean:
                continue
            if idx > 0 and chars:
                chars.extend(('\n', '\n'))
                boxes.extend((None, None))
            vlines = _visual_lines_in_rect(raw_bboxes, rect)
            distributed = _distribute_text_to_lines(clean, vlines)
            for l_idx, (line_text, lrect) in enumerate(distributed):
                if l_idx > 0:
                    chars.append(' ')
                    boxes.append(None)
                lx0, ly0, lx1, ly1 = lrect
                width = max(1.0, lx1 - lx0)
                n_ch = max(1, len(line_text))
                start = len(chars)
                for j, ch in enumerate(line_text):
                    cx0 = lx0 + width * (j / n_ch)
                    cx1 = lx0 + width * ((j + 1) / n_ch)
                    chars.append(ch)
                    boxes.append((cx0, ly0, cx1, ly1))
                lines.append((start, len(chars), lrect, (1.0, 0.0)))
        layouts[page_idx] = Layout(''.join(chars), boxes, lines)
    return layouts


class Book:
    def __init__(self, path, password=''):
        self.path = Path(path).resolve()
        self.format = format_badge(self.path)
        self.is_pdf = self.path.suffix.lower() == '.pdf'
        if self.is_pdf:
            self.doc = pdf.open(self.path)
            if self.doc.needs_pass and not self.doc.authenticate(password):
                self.doc.close()
                raise PasswordRequired('This PDF requires a password.')
            if not self.doc.page_count:
                self.doc.close()
                raise ValueError('This PDF has no pages.')
            self.toc = [(title, page-1) for _, title, page in self.doc.get_toc()
                        if 1 <= page <= len(self.doc)]
            self.title = (self.doc.metadata or {}).get('title') or self.path.stem
            self._unicode_layouts = {}
        else:
            data, toc, title, page_blocks = render_document(self.path, return_blocks=True)
            self.doc = pdf.open(stream=data, filetype='pdf')
            if not self.doc.page_count:
                self.doc.close()
                raise ValueError('This document has no pages.')
            self.toc = [(label, page) for label, page in toc if 0 <= page < len(self.doc)]
            self.title = title or self.path.stem
            self._unicode_layouts = _layouts_from_blocks(self.doc, page_blocks) if page_blocks else {}
        self.password = password
        self.cached = lru_cache(maxsize=8)(lambda n: self._unicode_layouts[n] if n in self._unicode_layouts else layout_for(self.doc[n]))
        self.ocr = {}

    def layout(self, index):
        return self.ocr[index] if index in self.ocr else self.cached(index)

    def trim_cache(self):
        self.cached.cache_clear()
        pdf.TOOLS.store_shrink(100)

    def close(self):
        self.cached.cache_clear()
        self.ocr.clear()
        if not self.doc.is_closed:
            self.doc.close()
        pdf.TOOLS.store_shrink(100)
