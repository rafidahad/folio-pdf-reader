"""Load Word (.docx), Markdown (.md), plain text (.txt), and pasted chats for reading aloud."""
from dataclasses import dataclass
from html import escape, unescape
import io
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

import pymupdf as pdf

SUPPORTED_EXTENSIONS = ('.pdf', '.docx', '.md', '.markdown', '.txt')
FILE_FILTER = 'Supported documents (*.pdf *.docx *.md *.markdown *.txt);;PDF documents (*.pdf);;Word documents (*.docx);;Markdown & text (*.md *.markdown *.txt)'

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
DC_NS = 'http://purl.org/dc/elements/1.1/'


@dataclass(frozen=True)
class ChatSegment:
    """One spoken sentence from pasted text or a chat transcript."""
    speaker: str
    text: str
    start: int
    end: int


def is_supported(path):
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


def format_badge(path):
    suffix = Path(path).suffix.lower()
    return {
        '.pdf': 'PDF',
        '.docx': 'WORD',
        '.md': 'MD',
        '.markdown': 'MD',
        '.txt': 'TXT',
    }.get(suffix, suffix.lstrip('.').upper() or 'DOC')


def _inline_markdown(text):
    """Convert inline Markdown formatting into clean, readable HTML."""
    tokens = []

    def stash(html_fragment):
        tokens.append(html_fragment)
        return f'\x00{len(tokens) - 1}\x00'

    # Inline code first so formatting inside backticks stays literal.
    text = re.sub(r'`([^`]+)`', lambda m: stash(f'<code>{escape(m.group(1))}</code>'), text)
    # Images become their alt text (or nothing if decorative).
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)',
                  lambda m: stash(f'<em>{escape(m.group(1))}</em>' if m.group(1).strip() else ''), text)
    # Links show only the human-readable label so narration does not spell URLs.
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', lambda m: stash(f'<span class="link">{escape(m.group(1))}</span>'), text)

    escaped = escape(text)
    escaped = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escaped)
    escaped = re.sub(r'__(.+?)__', r'<strong>\1</strong>', escaped)
    escaped = re.sub(r'(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)', r'<em>\1</em>', escaped)
    escaped = re.sub(r'(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)', r'<em>\1</em>', escaped)
    escaped = re.sub(r'~~(.+?)~~', r'<s>\1</s>', escaped)

    for idx, fragment in enumerate(tokens):
        escaped = escaped.replace(f'\x00{idx}\x00', fragment)
    return escaped


def markdown_to_html(text, fallback_title='Document'):
    """Convert Markdown text to clean semantic HTML plus extracted title."""
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    out = []
    title = None
    i = 0
    n = len(lines)

    def flush_paragraph(buf):
        if buf:
            joined = ' '.join(part.strip() for part in buf if part.strip())
            if joined:
                out.append(f'<p>{_inline_markdown(joined)}</p>')
            buf.clear()

    paragraph = []
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line ends paragraph.
        if not stripped:
            flush_paragraph(paragraph)
            i += 1
            continue

        # Fenced code block.
        if stripped.startswith('```') or stripped.startswith('~~~'):
            flush_paragraph(paragraph)
            fence = stripped[:3]
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith(fence):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            out.append(f'<pre><code>{escape(chr(10).join(code_lines))}</code></pre>')
            continue

        # Horizontal rule.
        if re.fullmatch(r'(?:[-*_]\s*){3,}', stripped):
            flush_paragraph(paragraph)
            out.append('<hr/>')
            i += 1
            continue

        # ATX heading (#..######).
        heading = re.match(r'^(#{1,6})\s+(.+?)\s*#*\s*$', stripped)
        if heading:
            flush_paragraph(paragraph)
            level = len(heading.group(1))
            raw = heading.group(2).strip()
            if title is None and level <= 2:
                title = re.sub(r'[*_`~\[\]]', '', raw).strip()
            out.append(f'<h{level}>{_inline_markdown(raw)}</h{level}>')
            i += 1
            continue

        # Setext heading (underlined by === or ---).
        if i + 1 < n and re.fullmatch(r'=+|-+', lines[i + 1].strip()) and not stripped.startswith(('>', '-', '*', '+')):
            flush_paragraph(paragraph)
            level = 1 if lines[i + 1].strip().startswith('=') else 2
            if title is None:
                title = re.sub(r'[*_`~\[\]]', '', stripped).strip()
            out.append(f'<h{level}>{_inline_markdown(stripped)}</h{level}>')
            i += 2
            continue

        # Blockquote.
        if stripped.startswith('>'):
            flush_paragraph(paragraph)
            quote = []
            while i < n and lines[i].strip().startswith('>'):
                quote.append(re.sub(r'^>\s?', '', lines[i].strip()))
                i += 1
            out.append(f'<blockquote><p>{_inline_markdown(" ".join(quote))}</p></blockquote>')
            continue

        # Pipe table (header row + separator row).
        if '|' in stripped and i + 1 < n and re.fullmatch(r'\|?[\s:|-]+\|[\s:|-]*\|?', lines[i + 1].strip()):
            flush_paragraph(paragraph)
            def cells(row_text):
                row_text = row_text.strip().strip('|')
                return [c.strip() for c in row_text.split('|')]
            headers = cells(stripped)
            i += 2
            rows = []
            while i < n and '|' in lines[i].strip() and lines[i].strip():
                rows.append(cells(lines[i]))
                i += 1
            table = ['<table><thead><tr>']
            table.extend(f'<th>{_inline_markdown(c)}</th>' for c in headers)
            table.append('</tr></thead><tbody>')
            for r in rows:
                table.append('<tr>' + ''.join(f'<td>{_inline_markdown(c)}</td>' for c in r) + '</tr>')
            table.append('</tbody></table>')
            out.append(''.join(table))
            continue

        # Unordered list (-, *, +).
        if re.match(r'^[-*+]\s+', stripped):
            flush_paragraph(paragraph)
            items = []
            while i < n and re.match(r'^\s*[-*+]\s+', lines[i]):
                item = re.sub(r'^\s*[-*+]\s+', '', lines[i]).strip()
                item = re.sub(r'^\[([ xX])\]\s+', lambda m: ('Done: ' if m.group(1).lower() == 'x' else 'To do: '), item)
                items.append(f'<li>{_inline_markdown(item)}</li>')
                i += 1
            out.append('<ul>' + ''.join(items) + '</ul>')
            continue

        # Ordered list (1. item).
        if re.match(r'^\d+[.)]\s+', stripped):
            flush_paragraph(paragraph)
            items = []
            while i < n and re.match(r'^\s*\d+[.)]\s+', lines[i]):
                item = re.sub(r'^\s*\d+[.)]\s+', '', lines[i]).strip()
                items.append(f'<li>{_inline_markdown(item)}</li>')
                i += 1
            out.append('<ol>' + ''.join(items) + '</ol>')
            continue

        paragraph.append(line)
        i += 1

    flush_paragraph(paragraph)
    return '\n'.join(out) or '<p></p>', title or fallback_title


def plaintext_to_html(text, fallback_title='Text'):
    """Convert plain text into clean paragraph HTML."""
    blocks = re.split(r'\n\s*\n+', text.replace('\r\n', '\n').replace('\r', '\n').strip())
    html_parts = []
    for block in blocks:
        lines = [escape(line.strip()) for line in block.split('\n') if line.strip()]
        if lines:
            html_parts.append('<p>' + '<br/>'.join(lines) + '</p>')
    return '\n'.join(html_parts) or '<p></p>', fallback_title


def _wtag(name):
    return f'{{{W_NS}}}{name}'


def _docx_heading_level(style_id, style_names):
    """Map a Word paragraph style ID/name to HTML heading level 1..6, or None."""
    if not style_id:
        return None
    candidates = [style_id, style_names.get(style_id, '')]
    for cand in candidates:
        low = cand.strip().lower()
        if low == 'title':
            return 1
        if low == 'subtitle':
            return 2
        m = re.match(r'^heading\s*([1-6])$', low)
        if m:
            return int(m.group(1))
    return None


def _docx_paragraph_html(p_elem):
    """Render runs inside a Word <w:p> element into inline HTML."""
    parts = []
    for node in p_elem.iter():
        tag = node.tag
        if tag == _wtag('r'):
            rpr = node.find(_wtag('rPr'))
            bold = rpr is not None and rpr.find(_wtag('b')) is not None
            italic = rpr is not None and rpr.find(_wtag('i')) is not None
            run_text = []
            for child in node:
                if child.tag == _wtag('t') and child.text:
                    run_text.append(escape(child.text))
                elif child.tag == _wtag('tab'):
                    run_text.append(' ')
                elif child.tag in (_wtag('br'), _wtag('cr')):
                    run_text.append('<br/>')
            chunk = ''.join(run_text)
            if chunk:
                if bold:
                    chunk = f'<strong>{chunk}</strong>'
                if italic:
                    chunk = f'<em>{chunk}</em>'
                parts.append(chunk)
    return ''.join(parts).strip()


def docx_to_html(path):
    """Parse a Microsoft Word (.docx) archive into clean semantic HTML and title."""
    path = Path(path)
    try:
        zf = zipfile.ZipFile(path, 'r')
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError(f'Could not open Word document: {path.name}') from exc

    with zf:
        if 'word/document.xml' not in zf.namelist():
            raise ValueError(f'{path.name} is not a valid Word (.docx) document.')

        title = None
        if 'docProps/core.xml' in zf.namelist():
            try:
                core = ET.fromstring(zf.read('docProps/core.xml'))
                t_elem = core.find(f'.//{{{DC_NS}}}title')
                if t_elem is not None and t_elem.text and t_elem.text.strip():
                    title = t_elem.text.strip()
            except ET.ParseError:
                pass

        style_names = {}
        if 'word/styles.xml' in zf.namelist():
            try:
                styles = ET.fromstring(zf.read('word/styles.xml'))
                for st in styles.findall(_wtag('style')):
                    sid = st.attrib.get(_wtag('styleId'))
                    name_el = st.find(_wtag('name'))
                    if sid and name_el is not None:
                        val = name_el.attrib.get(_wtag('val'), '')
                        if val:
                            style_names[sid] = val
            except ET.ParseError:
                pass

        doc_xml = ET.fromstring(zf.read('word/document.xml'))
        body = doc_xml.find(_wtag('body'))
        if body is None:
            return '<p></p>', title or path.stem

        out = []
        in_list = False

        def close_list():
            nonlocal in_list
            if in_list:
                out.append('</ul>')
                in_list = False

        for child in body:
            if child.tag == _wtag('p'):
                content = _docx_paragraph_html(child)
                if not content:
                    close_list()
                    continue
                ppr = child.find(_wtag('pPr'))
                style_id = None
                has_num = False
                if ppr is not None:
                    pst = ppr.find(_wtag('pStyle'))
                    if pst is not None:
                        style_id = pst.attrib.get(_wtag('val'))
                    has_num = ppr.find(_wtag('numPr')) is not None
                level = _docx_heading_level(style_id, style_names)
                if level is not None:
                    close_list()
                    plain = re.sub(r'<[^>]+>', '', content).strip()
                    if title is None and level <= 2 and plain:
                        title = plain
                    out.append(f'<h{level}>{content}</h{level}>')
                elif has_num:
                    if not in_list:
                        out.append('<ul>')
                        in_list = True
                    out.append(f'<li>{content}</li>')
                else:
                    close_list()
                    out.append(f'<p>{content}</p>')
            elif child.tag == _wtag('tbl'):
                close_list()
                rows_html = []
                for tr in child.findall(_wtag('tr')):
                    cells_html = []
                    for tc in tr.findall(_wtag('tc')):
                        cell_paras = [_docx_paragraph_html(p) for p in tc.findall(_wtag('p'))]
                        cell_text = '<br/>'.join(c for c in cell_paras if c)
                        cells_html.append(f'<td>{cell_text}</td>')
                    if cells_html:
                        rows_html.append('<tr>' + ''.join(cells_html) + '</tr>')
                if rows_html:
                    out.append('<table><tbody>' + ''.join(rows_html) + '</tbody></table>')

        close_list()

    return '\n'.join(out) or '<p></p>', title or path.stem


STORY_CSS = """
body {
    font-family: sans-serif;
    font-size: 11.2pt;
    line-height: 1.58;
    color: #1c2823;
}
h1 { font-size: 19pt; line-height: 1.28; margin-top: 14pt; margin-bottom: 8pt; color: #163d2f; }
h2 { font-size: 15pt; line-height: 1.32; margin-top: 13pt; margin-bottom: 6pt; color: #1f4d3c; }
h3 { font-size: 12.5pt; line-height: 1.35; margin-top: 10pt; margin-bottom: 4pt; color: #2b5d4b; }
h4, h5, h6 { font-size: 11.2pt; margin-top: 8pt; margin-bottom: 4pt; color: #2b5d4b; }
p { margin-top: 0; margin-bottom: 8pt; }
ul, ol { margin-top: 2pt; margin-bottom: 8pt; padding-left: 18pt; }
li { margin-bottom: 3pt; }
blockquote {
    margin: 8pt 0 8pt 6pt;
    padding-left: 10pt;
    border-left: 3pt solid #7fa595;
    color: #42554d;
}
code {
    font-family: monospace;
    font-size: 9.8pt;
    background-color: #eef2ee;
}
pre {
    font-family: monospace;
    font-size: 9.4pt;
    line-height: 1.45;
    background-color: #eef2ee;
    padding: 8pt;
    margin: 8pt 0;
}
table {
    border-collapse: collapse;
    margin: 8pt 0;
    width: 100%;
}
th, td {
    border: 0.6pt solid #c6d0c8;
    padding: 5pt 7pt;
    text-align: left;
}
th { background-color: #eef3ef; font-weight: bold; }
hr { border: 0; border-top: 0.8pt solid #cdd6ce; margin: 10pt 0; }
.link { color: #1f5c48; text-decoration: underline; }
"""


BANGLA_RE = re.compile(r'[\u0980-\u09FF]')


def _find_bengali_font():
    """Locate an installed Bengali TTF font for crisp Story PDF typesetting."""
    candidates = (
        Path('/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf'),
        Path('/usr/share/fonts/truetype/noto/NotoSerifBengali-Regular.ttf'),
        Path('/usr/share/fonts/noto/NotoSansBengali-Regular.ttf'),
        Path('/run/host/fonts/truetype/noto/NotoSansBengali-Regular.ttf'),
        Path('/run/host/fonts/noto/NotoSansBengali-Regular.ttf'),
        Path('/usr/share/fonts/truetype/freefont/FreeSans.ttf'),
        Path('/run/host/fonts/truetype/freefont/FreeSans.ttf'),
        Path('/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf'),
        Path('C:/Windows/Fonts/Nirmala.ttf'),
        Path('C:/Windows/Fonts/Vrinda.ttf'),
    )
    for font_path in candidates:
        if font_path.is_file():
            return font_path
    return None


def _tag_blocks_for_unicode(body_html):
    """Attach stable IDs to block elements and capture their exact clean Unicode text."""
    block_texts = {}
    counter = 0

    def repl(match):
        nonlocal counter
        tag, attrs, inner = match.group(1), match.group(2), match.group(3)
        plain = unescape(re.sub(r'<[^>]+>', ' ', inner))
        plain = ' '.join(plain.split())
        bid = f'folio-b{counter}'
        counter += 1
        block_texts[bid] = plain
        return f'<{tag}{attrs} id="{bid}">{inner}</{tag}>'

    tagged = re.sub(
        r'<(h[1-6]|p|li|th|td|pre)(\b[^>]*)>(.*?)</\1>',
        repl,
        body_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return tagged, block_texts


def html_to_pdf_bytes(body_html, title='Document', return_blocks=False):
    """Typeset semantic HTML into a clean paginated PDF and return (pdf_bytes, toc[, page_blocks])."""
    has_bangla = bool(BANGLA_RE.search(body_html))
    block_texts = {}
    render_html = body_html
    extra_css = ''
    archive = None
    if has_bangla:
        render_html, block_texts = _tag_blocks_for_unicode(body_html)
        font_path = _find_bengali_font()
        if font_path is not None:
            archive = pdf.Archive(str(font_path.parent))
            extra_css = (
                f'@font-face {{ font-family: "FolioBengali"; src: url("{font_path.name}"); }}\n'
                'body, h1, h2, h3, h4, h5, h6, p, li, th, td, blockquote '
                '{ font-family: "FolioBengali", sans-serif; }\n'
            )

    full_html = f'<html><head><title>{escape(title)}</title></head><body>{render_html}</body></html>'
    story = pdf.Story(html=full_html, user_css=STORY_CSS + '\n' + extra_css, archive=archive)
    mediabox = pdf.paper_rect('letter')
    where = mediabox + (54, 52, -54, -52)
    buf = io.BytesIO()
    writer = pdf.DocumentWriter(buf)
    toc = []
    seen = set()
    page_blocks = {}
    seen_blocks = set()
    page_no = 0
    more = True
    while more:
        page_no += 1
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)

        def collect(el):
            if el.heading and el.text:
                heading_text = ' '.join(el.text.split())
                key = (page_no, heading_text)
                if heading_text and key not in seen:
                    seen.add(key)
                    toc.append((heading_text, page_no - 1))
            if has_bangla and el.open_close == 1 and el.id in block_texts and el.id not in seen_blocks:
                seen_blocks.add(el.id)
                text_val = block_texts[el.id]
                if text_val:
                    page_blocks.setdefault(page_no - 1, []).append((text_val, tuple(el.rect)))

        story.element_positions(collect)
        story.draw(dev)
        writer.end_page()
    writer.close()
    if return_blocks:
        return buf.getvalue(), toc, (page_blocks if has_bangla else None)
    return buf.getvalue(), toc


def render_document(path, return_blocks=False):
    """Convert .docx, .md, .markdown, or .txt into (pdf_bytes, toc, title[, page_blocks])."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == '.docx':
        body_html, title = docx_to_html(path)
    elif suffix in ('.md', '.markdown'):
        raw = path.read_text(encoding='utf-8', errors='replace')
        body_html, title = markdown_to_html(raw, fallback_title=path.stem)
    elif suffix == '.txt':
        raw = path.read_text(encoding='utf-8', errors='replace')
        body_html, title = plaintext_to_html(raw, fallback_title=path.stem)
    else:
        raise ValueError(f'Unsupported file type: {suffix or path.name}')
    if return_blocks:
        data, toc, page_blocks = html_to_pdf_bytes(body_html, title=title, return_blocks=True)
        return data, toc, title, page_blocks
    data, toc = html_to_pdf_bytes(body_html, title=title)
    return data, toc, title


def markdown_preview_html(text, theme='light'):
    """Render Markdown into themed HTML suitable for QTextBrowser live preview."""
    body_html, _ = markdown_to_html(text, fallback_title='Preview')
    dark = (theme == 'dark')
    fg = '#ebf1ee' if dark else '#1c2e27'
    muted = '#9db2a8' if dark else '#51665c'
    heading = '#a7dec5' if dark else '#163d2f'
    code_bg = '#24302c' if dark else '#edf2ec'
    border = '#32423d' if dark else '#cfd8ce'
    th_bg = '#202d28' if dark else '#eef3ee'
    link = '#72d2ab' if dark else '#1e5c45'
    return f"""<html><head><style>
body {{ font-family: Inter, Lato, "Segoe UI", sans-serif; font-size: 14.5px; line-height: 1.62; color: {fg}; margin: 4px 6px; }}
h1 {{ font-size: 23px; color: {heading}; margin: 14px 0 8px 0; }}
h2 {{ font-size: 18.5px; color: {heading}; margin: 14px 0 6px 0; }}
h3 {{ font-size: 15.5px; color: {heading}; margin: 12px 0 4px 0; }}
p {{ margin: 0 0 10px 0; }}
ul, ol {{ margin: 4px 0 10px 0; }}
li {{ margin: 3px 0; }}
blockquote {{ margin: 8px 0; padding: 6px 12px; border-left: 3px solid {link}; color: {muted}; background: {th_bg}; }}
code {{ font-family: monospace; font-size: 13px; background-color: {code_bg}; padding: 1px 4px; }}
pre {{ font-family: monospace; font-size: 13px; background-color: {code_bg}; padding: 10px 12px; margin: 10px 0; border: 1px solid {border}; }}
table {{ border-collapse: collapse; margin: 12px 0; width: 100%; }}
th, td {{ border: 1px solid {border}; padding: 7px 10px; text-align: left; vertical-align: top; }}
th {{ background-color: {th_bg}; color: {heading}; font-weight: 600; }}
hr {{ border: 0; border-top: 1px solid {border}; margin: 14px 0; }}
.link {{ color: {link}; text-decoration: underline; }}
</style></head><body>{body_html}</body></html>"""


def looks_like_markdown(text):
    """Heuristic check for whether pasted text contains Markdown structure worth previewing."""
    if not text or not text.strip():
        return False
    score = 0
    if re.search(r'(?m)^\s{0,3}#{1,6}\s+\S', text):
        score += 2
    if re.search(r'(?m)^\|?.+\|.+\n\s*\|?[\s:|-]+\|[\s:|-]*\|?\s*$', text):
        score += 3
    if re.search(r'(?m)^\s*```', text):
        score += 2
    if re.search(r'\*\*[^*\n]+\*\*', text):
        score += 2
    if re.search(r'\[[^\]\n]+\]\(https?://[^)\n]+\)', text):
        score += 2
    if re.search(r'(?m)^\s*[-*+]\s+\S', text) and re.search(r'(?m)^\s*(?:---+|\*\*\*+)\s*$', text):
        score += 2
    if re.search(r'(?m)^\s*>\s+\S', text):
        score += 1
    if re.search(r'`[^`\n]+`', text):
        score += 1
    return score >= 2


def clean_for_speech(text):
    """Strip Markdown, code/bracket noise, stars, and raw URLs so narration sounds natural."""
    if not text:
        return ''
    # Remove fenced code markers while keeping readable inner text.
    text = re.sub(r'```[a-zA-Z0-9_+-]*\s*\n?', ' ', text)
    text = text.replace('```', ' ')
    # Unwrap inline backticks BEFORE link extraction so `[label](url)` is caught too.
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = text.replace('`', '')
    # Remove HTML tags.
    text = re.sub(r'</?[a-zA-Z][^>]*>', ' ', text)
    # Remove backslash escapes like \* \[ \] \{ \}.
    text = re.sub(r'\\([\\`*_{}\[\]()#+\-.!|])', r'\1', text)
    # Images -> alt text; Markdown links -> human label.
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Bare URLs -> clean domain/path without spelling https://.
    text = re.sub(r'https?://(?:www\.)?([^\s)]+)', lambda m: m.group(1).rstrip('/.,;:'), text)
    # Drop horizontal rule lines.
    text = re.sub(r'(?m)^\s*(?:[-*_]\s*){3,}$', ' ', text)
    # Strip Markdown structural prefixes.
    text = re.sub(r'(?m)^\s{0,3}#{1,6}\s+', '', text)
    text = re.sub(r'(?m)^\s*>\s?', '', text)
    text = re.sub(r'(?m)^\s*[-*+•]\s+\[([ xX])\]\s+',
                  lambda m: ('Done: ' if m.group(1).lower() == 'x' else 'To do: '), text)
    text = re.sub(r'(?m)^\s*[-*+•]\s+', '', text)
    # Strip emphasis markers (*, **, ***, _, __, ~~) without mangling snake_case.
    text = re.sub(r'\*{1,3}|~~|__|(?<!\w)_|_(?!\w)', '', text)
    # Strip bracket/brace/pipe/hash symbols that TTS reads awkwardly as "left brace" / "bracket" / "star".
    text = re.sub(r'[\{\}\[\]\|~^#<>\\*]', ' ', text)
    # Clean repeated separator dashes/equals (---, ===) while keeping normal hyphens and em-dashes.
    text = re.sub(r'[-=]{3,}', ' ', text)
    # Normalize spacing before punctuation.
    text = re.sub(r'\s+([,.;:!?।॥])', r'\1', text)
    return ' '.join(text.split())


# Matches common chat message prefixes:
#   "Alice: Hello", "User: Hi", "[14:22] Bob: Hey", "12/7/26, 2:30 PM - Alice: Yo"
CHAT_TIMESTAMP_RE = re.compile(
    r'^(?:'
    r'(?:\[[^\]]{3,28}\]\s*)'
    r'|(?:\d{1,4}[/-]\d{1,2}[/-]\d{1,4}[,\s]+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?\s*[-–]\s*)'
    r')([A-Za-z][A-Za-z0-9 _.-]{0,28}):\s+(.*)$'
)
CHAT_PLAIN_RE = re.compile(r'^([A-Za-z][A-Za-z0-9 ._-]{0,24}):\s+(.*)$')
DIALOGUE_ROLES = {
    'user', 'assistant', 'human', 'ai', 'chatgpt', 'claude', 'gemini', 'bot',
    'me', 'you', 'interviewer', 'candidate', 'host', 'guest', 'student', 'teacher',
}
NON_SPEAKER_LABELS = {
    'note', 'warning', 'tip', 'important', 'caution', 'example', 'summary',
    'chapter', 'section', 'figure', 'table', 'http', 'https', 'mailto',
    'subject', 'date', 'from', 'to', 'cc', 're', 'step', 'rule', 'goal',
    'result', 'impact', 'action', 'stack', 'tech', 'skills', 'tools',
    'output', 'input', 'error', 'fix', 'pros', 'cons', 'overview', 'context',
    'title', 'author', 'source', 'license', 'status', 'version', 'usage',
}
TABLE_SEP_RE = re.compile(r'^\s*\|?[\s:|-]+\|[\s:|-]*\|?\s*$')


def _split_table_cells(row_line):
    text = row_line.strip()
    if text.startswith('|'):
        text = text[1:]
    if text.endswith('|'):
        text = text[:-1]
    return [cell.strip() for cell in text.split('|')]


def _table_row_speech(headers, cells):
    """Turn a single table row into clear, natural spoken sentences paired with column headers."""
    clean_headers = [clean_for_speech(h) for h in headers]
    clean_cells = [clean_for_speech(c) for c in cells]
    pairs = [(h, c) for h, c in zip(clean_headers, clean_cells) if c]
    if not pairs:
        return ''
    if len(pairs) == 1:
        h, c = pairs[0]
        return f'{h}: {c}.' if h else f'{c}.'
    # First column acts as the row's subject; remaining columns pair Header: Value.
    first_h, first_val = pairs[0]
    parts = [first_val.rstrip('.!?') + '.']
    for h, val in pairs[1:]:
        clean_val = val.rstrip('.!?')
        if h and len(pairs) > 2:
            parts.append(f'{h}: {clean_val}.')
        elif h and len(pairs) == 2 and first_h and first_h.lower() not in ('item', 'element', 'name', 'key', 'metric', 'feature'):
            parts.append(f'{h}: {clean_val}.')
        else:
            parts.append(f'{clean_val}.')
    return ' '.join(parts)


def _split_prose_sentences(speaker, raw_chunk, base_offset, clean_markdown=True):
    abbreviations_re = re.compile(
        r"\b(?:Dr|Mr|Mrs|Ms|Prof|Rev|Figs?|Eqs?|Refs?|Secs?|i\.e|e\.g)\.(?=\s+\w)",
        flags=re.IGNORECASE,
    )
    sentence_re = re.compile(r'(?:[.!?।॥。！？]+[”’"\')\*`]*)(?=\s|$)|\n\n+')
    abbrevs = {m.end() for m in abbreviations_re.finditer(raw_chunk)}
    stops = [m.end() for m in sentence_re.finditer(raw_chunk) if m.end() not in abbrevs]
    pos = 0
    result = []
    for stop in [*stops, len(raw_chunk)]:
        a, b = pos, stop
        pos = stop
        while a < b and raw_chunk[a].isspace():
            a += 1
        while b > a and raw_chunk[b - 1].isspace():
            b -= 1
        if a >= b:
            continue
        piece = raw_chunk[a:b]
        spoken = clean_for_speech(piece) if clean_markdown else ' '.join(piece.split())
        if spoken and any(ch.isalnum() for ch in spoken):
            result.append(ChatSegment(speaker, spoken, base_offset + a, base_offset + b))
    return result


def _looks_like_chat_transcript(lines_with_offsets):
    """Decide conservatively whether lines represent a real multi-speaker chat."""
    timestamped = 0
    plain_counts = {}
    role_hits = 0
    markdown_headings = 0
    for stripped, _start, _end in lines_with_offsets:
        if re.match(r'^\s{0,3}#{1,6}\s+\S', stripped):
            markdown_headings += 1
            continue
        if stripped.lstrip().startswith(('-', '*', '+', '>', '|', '`')):
            continue
        mt = CHAT_TIMESTAMP_RE.match(stripped)
        if mt:
            name = mt.group(1).strip()
            if name.lower() not in NON_SPEAKER_LABELS:
                timestamped += 1
                plain_counts[name] = plain_counts.get(name, 0) + 1
            continue
        mp = CHAT_PLAIN_RE.match(stripped)
        if mp:
            name = mp.group(1).strip()
            low = name.lower()
            if low in NON_SPEAKER_LABELS or len(name.split()) > 3:
                continue
            plain_counts[name] = plain_counts.get(name, 0) + 1
            if low in DIALOGUE_ROLES:
                role_hits += 1
    if timestamped >= 2:
        return True
    if role_hits >= 2:
        return True
    if markdown_headings >= 2:
        return False
    # At least two distinct speakers, with at least one speaking more than once OR short dialogue lines.
    if len(plain_counts) >= 2 and (max(plain_counts.values()) >= 2 or len(lines_with_offsets) <= 12):
        return True
    return False


def parse_paste_segments(text, chat_mode=True, clean_markdown=True):
    """Split pasted text, Markdown (including smart tables), or chats into spoken ChatSegments."""
    if not text or not text.strip():
        return []

    raw_lines = text.splitlines(keepends=True)
    lines = []
    pos = 0
    for ln in raw_lines:
        stripped = ln.rstrip('\r\n')
        lines.append((stripped, pos, pos + len(stripped), pos + len(ln)))
        pos += len(ln)

    is_chat = chat_mode and _looks_like_chat_transcript([(s, a, b) for s, a, b, _ in lines])
    segments = []
    i = 0
    n = len(lines)
    current_speaker = ''
    prose_start = None
    prose_end = None

    def flush_prose():
        nonlocal prose_start, prose_end
        if prose_start is not None and prose_end is not None and prose_end > prose_start:
            segments.extend(_split_prose_sentences(
                current_speaker if is_chat else '',
                text[prose_start:prose_end],
                prose_start,
                clean_markdown=clean_markdown,
            ))
        prose_start = prose_end = None

    while i < n:
        stripped, lstart, lend, lnext = lines[i]

        # 1. Smart Markdown pipe table handling: read row-by-row paired with column headers!
        if (clean_markdown and '|' in stripped and i + 1 < n
                and TABLE_SEP_RE.match(lines[i + 1][0]) and '-' in lines[i + 1][0]):
            flush_prose()
            headers = _split_table_cells(stripped)
            i += 2  # skip header + separator line
            while i < n and '|' in lines[i][0] and lines[i][0].strip():
                r_stripped, r_start, r_end, _ = lines[i]
                if not TABLE_SEP_RE.match(r_stripped):
                    spoken = _table_row_speech(headers, _split_table_cells(r_stripped))
                    if spoken and any(ch.isalnum() for ch in spoken):
                        segments.append(ChatSegment(current_speaker if is_chat else '', spoken, r_start, r_end))
                i += 1
            continue

        # 2. Horizontal rules (--- / ***) -> skip completely without reading.
        if clean_markdown and re.fullmatch(r'\s*(?:[-*_]\s*){3,}\s*', stripped):
            flush_prose()
            i += 1
            continue

        # 3. Markdown headings (# ...) -> flush so each heading is spoken cleanly on its own.
        if clean_markdown and re.match(r'^\s{0,3}#{1,6}\s+\S', stripped):
            flush_prose()
            spoken = clean_for_speech(stripped)
            if spoken and any(ch.isalnum() for ch in spoken):
                segments.append(ChatSegment(current_speaker if is_chat else '', spoken, lstart, lend))
            i += 1
            continue

        # 4. Chat turn detection (only when transcript actually looks like a chat).
        if is_chat and not stripped.lstrip().startswith(('-', '*', '+', '>', '|', '`')):
            m = CHAT_TIMESTAMP_RE.match(stripped) or CHAT_PLAIN_RE.match(stripped)
            if m:
                name = m.group(1).strip()
                if name.lower() not in NON_SPEAKER_LABELS and len(name.split()) <= 3:
                    flush_prose()
                    current_speaker = name
                    body_start = lstart + m.start(2)
                    prose_start = body_start
                    prose_end = lend
                    i += 1
                    continue

        # 5. Bullet / numbered list items -> keep each list item distinct so items pause cleanly.
        if clean_markdown and re.match(r'^\s*(?:[-*+•]|\d+[.)])\s+\S', stripped):
            flush_prose()
            prose_start = lstart
            prose_end = lend
            i += 1
            continue

        # 6. Blank line ends current paragraph block.
        if not stripped.strip():
            flush_prose()
            i += 1
            continue

        # Continuation prose line.
        if prose_start is None:
            prose_start = lstart
        prose_end = lend
        i += 1

    flush_prose()
    return segments
