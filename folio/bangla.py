"""Bangladeshi Bangla language detection, speech text normalization, and ONNX VITS synthesis."""
from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata

from .runtime import ROOT, bangla_model_dir

BANGLA_VOICE_ID = 'bangla:vits'
BANGLA_VOICE_LABEL = 'Bangladeshi VITS · Bangla'
BANGLA_SAMPLE_TEXT = 'আসসালামু আলাইকুম! এটি আমার কণ্ঠ, আর আমি আপনার বাংলা নথি ও বই পড়ে শোনাব।'
BANGLA_ONNX_NAME = 'bangladeshi-vits.onnx'
BANGLA_META_NAME = 'bangladeshi-vits.json'

_BN_LETTER_RE = re.compile(r'[\u0985-\u09B9\u09DC-\u09DF\u09CE]')
_LATIN_LETTER_RE = re.compile(r'[A-Za-z]')
_BN_TO_ASCII = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')

# Standard Bangladeshi Bangla number words 0..99.
_NUM_0_99 = (
    'শূন্য', 'এক', 'দুই', 'তিন', 'চার', 'পাঁচ', 'ছয়', 'সাত', 'আট', 'নয়',
    'দশ', 'এগারো', 'বারো', 'তেরো', 'চৌদ্দ', 'পনেরো', 'ষোলো', 'সতেরো', 'আঠারো', 'উনিশ',
    'বিশ', 'একুশ', 'বাইশ', 'তেইশ', 'চব্বিশ', 'পঁচিশ', 'ছাব্বিশ', 'সাতাশ', 'আটাশ', 'ঊনত্রিশ',
    'ত্রিশ', 'একত্রিশ', 'বত্রিশ', 'তেত্রিশ', 'চৌত্রিশ', 'পঁয়ত্রিশ', 'ছত্রিশ', 'সাঁইত্রিশ', 'আটত্রিশ', 'ঊনচল্লিশ',
    'চল্লিশ', 'একচল্লিশ', 'বিয়াল্লিশ', 'তেতাল্লিশ', 'চুয়াল্লিশ', 'পঁয়তাল্লিশ', 'ছেচল্লিশ', 'সাতচল্লিশ', 'আটচল্লিশ', 'ঊনপঞ্চাশ',
    'পঞ্চাশ', 'একান্ন', 'বায়ান্ন', 'তিপ্পান্ন', 'চুয়ান্ন', 'পঞ্চান্ন', 'ছাপ্পান্ন', 'সাতান্ন', 'আটান্ন', 'ঊনষাট',
    'ষাট', 'একষট্টি', 'বাষট্টি', 'তেষট্টি', 'চৌষট্টি', 'পঁয়ষট্টি', 'ছেষট্টি', 'সাতষট্টি', 'আটষট্টি', 'ঊনসত্তর',
    'সত্তর', 'একাত্তর', 'বাহাত্তর', 'তিয়াত্তর', 'চুয়াত্তর', 'পঁচাত্তর', 'ছিয়াত্তর', 'সাতাত্তর', 'আটাত্তর', 'ঊনআশি',
    'আশি', 'একাশি', 'বিরাশি', 'তিরাশি', 'চুরাশি', 'পঁচাশি', 'ছিয়াশি', 'সাতাশি', 'আটাশি', 'ঊননব্বই',
    'নব্বই', 'একানব্বই', 'বিরানব্বই', 'তিরানব্বই', 'চুরানব্বই', 'পঁচানব্বই', 'ছিয়ানব্বই', 'সাতানব্বই', 'আটানব্বই', 'নিরানব্বই',
)

_TECH_LEXICON = {
    'pdf': 'পিডিএফ',
    'word': 'ওয়ার্ড',
    'docx': 'ডকএক্স',
    'markdown': 'মার্কডাউন',
    'md': 'এমডি',
    'txt': 'টেক্সট',
    'folio': 'ফোলিও',
    'api': 'এপিআই',
    'ai': 'এআই',
    'tts': 'টিটিএস',
    'cpu': 'সিপিইউ',
    'gpu': 'জিপিইউ',
    'ram': 'র‍্যাম',
    'vram': 'ভির‍্যাম',
    'ocr': 'ওসিআর',
    'url': 'ইউআরএল',
    'http': 'এইচটিটিপি',
    'https': 'এইচটিটিপিএস',
    'html': 'এইচটিএমএল',
    'css': 'সিএসএস',
    'json': 'জেসন',
    'xml': 'এক্সএমএল',
    'sql': 'এসকিউএল',
    'linux': 'লিনাক্স',
    'windows': 'উইন্ডোজ',
    'macos': 'ম্যাকওএস',
    'android': 'অ্যান্ড্রয়েড',
    'ios': 'আইওএস',
    'python': 'পাইথন',
    'java': 'জাভা',
    'javascript': 'জাভাস্ক্রিপ্ট',
    'google': 'গুগল',
    'microsoft': 'মাইক্রোসফট',
    'github': 'গিটহাব',
    'youtube': 'ইউটিউব',
    'facebook': 'ফেসবুক',
    'whatsapp': 'হোয়াটসঅ্যাপ',
    'chatgpt': 'চ্যাটজিপিটি',
    'claude': 'ক্লড',
    'gemini': 'জেমিনি',
    'offline': 'অফলাইন',
    'online': 'অনলাইন',
    'internet': 'ইন্টারনেট',
    'cloud': 'ক্লাউড',
    'server': 'সার্ভার',
    'email': 'ইমেইল',
    'app': 'অ্যাপ',
    'file': 'ফাইল',
    'document': 'ডকুমেন্ট',
    'text': 'টেক্সট',
    'audio': 'অডিও',
    'video': 'ভিডিও',
    'book': 'বুক',
    'audiobook': 'অডিওবুক',
    'page': 'পেজ',
    'note': 'নোট',
    'chapter': 'চ্যাপ্টার',
    'table': 'টেবিল',
    'bangla': 'বাংলা',
    'bengali': 'বেঙ্গলি',
    'bangladesh': 'বাংলাদেশ',
    'dhaka': 'ঢাকা',
    'tk': 'টাকা',
    'bdt': 'টাকা',
    'usd': 'ডলার',
    'dr': 'ডক্টর',
    'mr': 'মিস্টার',
    'mrs': 'মিসেস',
    'ms': 'মিস',
    'prof': 'প্রফেসর',
    'vs': 'বনাম',
}

_LETTER_BN = {
    'a': 'এ', 'b': 'বি', 'c': 'সি', 'd': 'ডি', 'e': 'ই', 'f': 'এফ', 'g': 'জি',
    'h': 'এইচ', 'i': 'আই', 'j': 'জে', 'k': 'কে', 'l': 'এল', 'm': 'এম', 'n': 'এন',
    'o': 'ও', 'p': 'পি', 'q': 'কিউ', 'r': 'আর', 's': 'এস', 't': 'টি', 'u': 'ইউ',
    'v': 'ভি', 'w': 'ডব্লিউ', 'x': 'এক্স', 'y': 'ওয়াই', 'z': 'জেড',
}

_DIGRAPH_PHONETIC = (
    ('tion', 'শন'), ('sion', 'শন'), ('ch', 'চ'), ('sh', 'শ'), ('th', 'থ'),
    ('ph', 'ফ'), ('gh', 'ঘ'), ('kh', 'খ'), ('bh', 'ভ'), ('dh', 'ধ'),
    ('ng', 'ং'), ('oo', 'উ'), ('ee', 'ই'), ('ai', 'এই'), ('au', 'অ'),
    ('ou', 'আউ'), ('ck', 'ক'), ('qu', 'কু'),
)
_CHAR_PHONETIC = {
    'a': 'আ', 'b': 'ব', 'c': 'ক', 'd': 'ড', 'e': 'এ', 'f': 'ফ', 'g': 'গ',
    'h': 'হ', 'i': 'ই', 'j': 'জ', 'k': 'ক', 'l': 'ল', 'm': 'ম', 'n': 'ন',
    'o': 'ও', 'p': 'প', 'q': 'ক', 'r': 'র', 's': 'স', 't': 'ট', 'u': 'উ',
    'v': 'ভ', 'w': 'ও', 'x': 'ক্স', 'y': 'ই', 'z': 'জ',
}


def bangla_vits_paths():
    """Return (onnx_path, meta_path) in the configured Bangla voice directory (supporting Flatpak extra-data)."""
    folder = bangla_model_dir()
    onnx_path = folder / BANGLA_ONNX_NAME
    meta_path = folder / BANGLA_META_NAME
    if not meta_path.is_file():
        bundled_meta = ROOT / 'voices/bangla' / BANGLA_META_NAME
        if bundled_meta.is_file():
            meta_path = bundled_meta
    return onnx_path, meta_path


def bangla_vits_available():
    """Whether the local Bangladeshi VITS ONNX model and tokenizer metadata are present."""
    onnx_path, meta_path = bangla_vits_paths()
    return onnx_path.is_file() and meta_path.is_file()


def is_bangla_text(text):
    """Return True when text is predominantly or substantially written in Bengali script."""
    if not text:
        return False
    bn_count = len(_BN_LETTER_RE.findall(text))
    if bn_count < 2:
        return False
    latin_count = len(_LATIN_LETTER_RE.findall(text))
    total = bn_count + latin_count
    if bn_count >= 20 and (bn_count / total) >= 0.12:
        return True
    if bn_count >= 4 and (bn_count / total) >= 0.20:
        return True
    return bn_count >= latin_count


def is_bangla_book(book, max_pages=3):
    """Detect whether an opened Book contains Bangla content (checks title and first pages)."""
    if book is None:
        return False
    samples = []
    if getattr(book, 'title', ''):
        samples.append(book.title)
    total_pages = len(book.doc) if getattr(book, 'doc', None) is not None else 0
    gathered_letters = 0
    for page_idx in range(min(total_pages, max_pages)):
        try:
            text = book.layout(page_idx).text
        except Exception:
            continue
        if text:
            samples.append(text[:1500])
            gathered_letters += len(_BN_LETTER_RE.findall(text[:1500])) + len(_LATIN_LETTER_RE.findall(text[:1500]))
            if gathered_letters >= 200:
                break
    return is_bangla_text('\n'.join(samples))


def int_to_bangla(n):
    """Convert an integer into spoken Bangladeshi Bangla words."""
    if n < 0:
        return 'মাইনাস ' + int_to_bangla(-n)
    if n < 100:
        return _NUM_0_99[n]
    parts = []
    if n >= 10_000_000:
        crore, n = divmod(n, 10_000_000)
        parts.append(f'{int_to_bangla(crore)} কোটি')
    if n >= 100_000:
        lakh, n = divmod(n, 100_000)
        parts.append(f'{int_to_bangla(lakh)} লক্ষ')
    if n >= 1_000:
        thousand, n = divmod(n, 1_000)
        parts.append(f'{int_to_bangla(thousand)} হাজার')
    if n >= 100:
        hundred, n = divmod(n, 100)
        parts.append(f'{_NUM_0_99[hundred]} শত')
    if n > 0:
        parts.append(_NUM_0_99[n])
    return ' '.join(parts)


def _transliterate_unknown_latin(word):
    low = word.lower()
    out = []
    i = 0
    n = len(low)
    while i < n:
        matched = False
        for pat, rep in _DIGRAPH_PHONETIC:
            if low.startswith(pat, i):
                out.append(rep)
                i += len(pat)
                matched = True
                break
        if not matched:
            ch = low[i]
            if ch.isdigit():
                out.append(_NUM_0_99[int(ch)])
            elif ch in _CHAR_PHONETIC:
                out.append(_CHAR_PHONETIC[ch])
            i += 1
    return ''.join(out)


def _replace_number(match):
    raw_num = match.group(1).translate(_BN_TO_ASCII).replace(',', '')
    suffix = match.group(2) or ''
    if '.' in raw_num:
        left, right = raw_num.split('.', 1)
        left_w = int_to_bangla(int(left)) if left else _NUM_0_99[0]
        right_w = ' '.join(_NUM_0_99[int(d)] for d in right if d.isdigit())
        spoken = f'{left_w} দশমিক {right_w}'.strip()
    else:
        try:
            val = int(raw_num)
        except ValueError:
            return match.group(0)
        # Very long digit sequences (phone numbers / IDs) read digit-by-digit.
        if len(raw_num) > 9:
            spoken = ' '.join(_NUM_0_99[int(d)] for d in raw_num)
        else:
            spoken = int_to_bangla(val)
    if suffix.startswith('-'):
        suffix = suffix[1:]
    if suffix == 'এর':
        return f'{spoken} এর'
    if suffix == 'শে':
        return f'{spoken}ে' if not spoken.endswith('ে') else spoken
    return f'{spoken}{suffix}' if suffix else spoken


def _replace_latin(match):
    word = match.group(1)
    suffix = match.group(2) or ''
    low = word.lower()
    if low in _TECH_LEXICON:
        bn = _TECH_LEXICON[low]
    elif word.isupper() and 2 <= len(word) <= 5 and word.isalpha():
        bn = ''.join(_LETTER_BN.get(ch.lower(), '') for ch in word)
    elif len(word) == 1 and word.isalpha():
        bn = _LETTER_BN.get(low, '')
    else:
        bn = _transliterate_unknown_latin(word)
    if suffix.startswith('-'):
        suffix = suffix[1:]
    return f'{bn}{suffix}'


def normalize_bangla_for_tts(text):
    """Convert Bangla/ASCII numerals, symbols, and English terms into clean speakable Bangla."""
    if not text:
        return ''
    text = unicodedata.normalize('NFC', text)
    # Currency and common symbols before digit expansion.
    text = re.sub(r'৳\s*([০-৯0-9,]+(?:\.[০-৯0-9]+)?)', r'\1 টাকা', text)
    text = re.sub(r'\$\s*([০-৯0-9,]+(?:\.[০-৯0-9]+)?)', r'\1 ডলার', text)
    text = text.replace('%', ' শতাংশ ')
    text = text.replace('&', ' এবং ')
    text = text.replace('+', ' প্লাস ')
    text = text.replace('=', ' সমান ')
    text = text.replace('॥', '।')
    text = text.replace('—', ', ').replace('–', ', ')
    # Expand Bangla and ASCII numerals (with optional commas, decimals, and Bangla suffixes).
    text = re.sub(
        r'([০-৯0-9]+(?:,[০-৯0-9]+)*(?:\.[০-৯0-9]+)?)(-?(?:এর|টি|টা|জন|শে|ই|রা|লা|ঠা|তম))?',
        _replace_number,
        text,
    )
    # Transliterate Latin words/acronyms (with optional attached Bangla suffix like Folio-র).
    text = re.sub(r'\b([A-Za-z][A-Za-z0-9]*)(-?[অ-হ\u09BE-\u09CD]+)?', _replace_latin, text)
    # Hyphens between Bangla words become spaces so character VITS pauses cleanly.
    text = text.replace('-', ' ')
    return ' '.join(text.split())


class BanglaVitsVoice:
    """ONNX Runtime runner for EMTIAZZ/bangladeshi-bangla-tts-vits with built-in normalization."""

    def __init__(self, session, meta_path):
        self.session = session
        meta = json.loads(Path(meta_path).read_text(encoding='utf-8'))
        self.sample_rate = int(meta['sample_rate'])
        self.char_to_id = {k: int(v) for k, v in meta['char_to_id'].items()}
        self.add_blank = bool(meta.get('add_blank', True))
        self.pad_id = int(meta.get('pad_id', 0))
        self.blank_id = int(meta.get('blank_id', 3))
        self.noise_scale = float(meta.get('noise_scale', 0.667))
        self.length_scale = float(meta.get('length_scale', 1.0))
        self.noise_scale_dp = float(meta.get('noise_scale_dp', 1.0))

    def encode(self, text):
        normalized = normalize_bangla_for_tts(text)
        ids = [self.char_to_id[ch] for ch in normalized if ch in self.char_to_id]
        if not ids:
            return []
        if self.add_blank:
            spaced = [self.blank_id] * (len(ids) * 2 + 1)
            spaced[1::2] = ids
            ids = spaced
        # Relative attention in the exported VITS graph expects sequence length >= 11.
        if len(ids) < 11:
            ids.extend([self.pad_id] * (11 - len(ids)))
        return ids

    @staticmethod
    def _split_chunks(text, limit=320):
        text = text.strip()
        while text:
            if len(text) <= limit:
                yield text
                return
            cut = limit
            for sep in ('। ', '? ', '! ', ', ', '; ', ' '):
                pos = text.rfind(sep, 1, limit + 1)
                if pos > limit // 3:
                    cut = pos + len(sep)
                    break
            yield text[:cut].strip()
            text = text[cut:].lstrip()

    def synthesize_pcm(self, text, speed=1.0):
        """Yield 16-bit mono PCM byte chunks at self.sample_rate."""
        import numpy as np

        speed = max(0.5, min(2.5, float(speed or 1.0)))
        scales = np.asarray(
            [self.noise_scale, self.length_scale / speed, self.noise_scale_dp],
            dtype=np.float32,
        )
        emitted = False
        for chunk in self._split_chunks(normalize_bangla_for_tts(text)):
            ids = [self.char_to_id[ch] for ch in chunk if ch in self.char_to_id]
            if not ids:
                continue
            if self.add_blank:
                spaced = [self.blank_id] * (len(ids) * 2 + 1)
                spaced[1::2] = ids
                ids = spaced
            if len(ids) < 11:
                ids.extend([self.pad_id] * (11 - len(ids)))
            x = np.asarray([ids], dtype=np.int64)
            xl = np.asarray([len(ids)], dtype=np.int64)
            audio = self.session.run(
                None,
                {'input': x, 'input_lengths': xl, 'scales': scales},
            )[0].reshape(-1)
            if audio.size:
                emitted = True
                yield np.rint(np.clip(audio, -1.0, 1.0) * 32767.0).astype('<i2').tobytes()
        if emitted:
            yield bytes(2 * round(0.12 * self.sample_rate / speed))
