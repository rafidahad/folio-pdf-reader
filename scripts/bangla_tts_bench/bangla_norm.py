"""Lightweight, zero-dependency Bangladeshi Bangla text normalizer for offline TTS."""
from __future__ import annotations

import re

BN_TO_ASCII = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Standard Bangladeshi Bangla number words 0..99
NUM_0_99 = [
    "শূন্য", "এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়",
    "দশ", "এগারো", "বারো", "তেরো", "চৌদ্দ", "পনেরো", "ষোলো", "সতেরো", "আঠারো", "উনিশ",
    "বিশ", "একুশ", "বাইশ", "তেইশ", "চব্বিশ", "পঁচিশ", "ছাব্বিশ", "সাতাশ", "আটাশ", "ঊনত্রিশ",
    "ত্রিশ", "একত্রিশ", "বত্রিশ", "তেত্রিশ", "চৌত্রিশ", "পঁয়ত্রিশ", "ছত্রিশ", "সাঁইত্রিশ", "আটত্রিশ", "ঊনচল্লিশ",
    "চল্লিশ", "একচল্লিশ", "বিয়াল্লিশ", "তেতাল্লিশ", "চুয়াল্লিশ", "পঁয়তাল্লিশ", "ছেচল্লিশ", "সাতচল্লিশ", "আটচল্লিশ", "ঊনপঞ্চাশ",
    "পঞ্চাশ", "একান্ন", "বায়ান্ন", "তিপ্পান্ন", "চুয়ান্ন", "পঞ্চান্ন", "ছাপ্পান্ন", "সাতান্ন", "আটান্ন", "ঊনষাট",
    "ষাট", "একষট্টি", "বাষট্টি", "তেষট্টি", "চৌষট্টি", "পঁয়ষট্টি", "ছেষট্টি", "সাতষট্টি", "আটষট্টি", "ঊনসত্তর",
    "সত্তর", "একাত্তর", "বাহাত্তর", "তিয়াত্তর", "চুয়াত্তর", "পঁচাত্তর", "ছিয়াত্তর", "সাতাত্তর", "আটাত্তর", "ঊনআশি",
    "আশি", "একাশি", "বিরাশি", "তিরাশি", "চুরাশি", "পঁচাশি", "ছিয়াশি", "সাতাশি", "আটাশি", "ঊননব্বই",
    "নব্বই", "একানব্বই", "বিরানব্বই", "তিরানব্বই", "চুরানব্বই", "পঁচানব্বই", "ছিয়ানব্বই", "সাতানব্বই", "আটানব্বই", "নিরানব্বই",
]

TECH_LEXICON = {
    "pdf": "পিডিএফ",
    "word": "ওয়ার্ড",
    "docx": "ডকএক্স",
    "markdown": "মার্কডাউন",
    "folio": "ফোলিও",
    "api": "এপিআই",
    "ai": "এআই",
    "tts": "টিটিএস",
    "cpu": "সিপিইউ",
    "gpu": "জিপিইউ",
    "ram": "র‍্যাম",
    "vram": "ভির‍্যাম",
    "ocr": "ওসিআর",
    "url": "ইউআরএল",
    "html": "এইচটিএমএল",
    "json": "জেসন",
    "linux": "লিনাক্স",
    "windows": "উইন্ডোজ",
    "offline": "অফলাইন",
    "cloud": "ক্লাউড",
    "app": "অ্যাপ",
    "file": "ফাইল",
    "text": "টেক্সট",
    "audio": "অডিও",
}

LETTER_BN = {
    "a": "এ", "b": "বি", "c": "সি", "d": "ডি", "e": "ই", "f": "এফ", "g": "জি",
    "h": "এইচ", "i": "আই", "j": "জে", "k": "কে", "l": "এল", "m": "এম", "n": "এন",
    "o": "ও", "p": "পি", "q": "কিউ", "r": "আর", "s": "এস", "t": "টি", "u": "ইউ",
    "v": "ভি", "w": "ডব্লিউ", "x": "এক্স", "y": "ওয়াই", "z": "জেড",
}


def int_to_bangla(n: int) -> str:
    if n < 0:
        return "মাইনাস " + int_to_bangla(-n)
    if n < 100:
        return NUM_0_99[n]
    parts: list[str] = []
    if n >= 10_000_000:
        crore, n = divmod(n, 10_000_000)
        parts.append(f"{int_to_bangla(crore)} কোটি")
    if n >= 100_000:
        lakh, n = divmod(n, 100_000)
        parts.append(f"{int_to_bangla(lakh)} লক্ষ")
    if n >= 1_000:
        thousand, n = divmod(n, 1_000)
        parts.append(f"{int_to_bangla(thousand)} হাজার")
    if n >= 100:
        hundred, n = divmod(n, 100)
        parts.append(f"{NUM_0_99[hundred]} শত")
    if n > 0:
        parts.append(NUM_0_99[n])
    return " ".join(parts)


def _replace_number(match: re.Match[str]) -> str:
    raw_num = match.group(1).translate(BN_TO_ASCII).replace(",", "")
    suffix = match.group(2) or ""
    if "." in raw_num:
        left, right = raw_num.split(".", 1)
        left_w = int_to_bangla(int(left)) if left else NUM_0_99[0]
        right_w = " ".join(NUM_0_99[int(d)] for d in right if d.isdigit())
        spoken = f"{left_w} দশমিক {right_w}".strip()
    else:
        val = int(raw_num)
        spoken = int_to_bangla(val)
    # Attach Bangla suffixes cleanly (e.g. ২৫শে -> পঁচিশে, ২১টি -> একুশটি, ৫,০০০-এর -> পাঁচ হাজারের)
    if suffix.startswith("-"):
        suffix = suffix[1:]
    if suffix == "এর":
        return f"{spoken} এর"
    if suffix == "শে":
        return f"{spoken}ে" if not spoken.endswith("ে") else spoken
    return f"{spoken}{suffix}" if suffix else spoken


def _replace_latin(match: re.Match[str]) -> str:
    word = match.group(1)
    suffix = match.group(2) or ""
    low = word.lower()
    if low in TECH_LEXICON:
        bn = TECH_LEXICON[low]
    elif word.isupper() and len(word) <= 5:
        bn = "".join(LETTER_BN.get(ch.lower(), "") for ch in word)
    else:
        # Simple phonetic fallback for unknown short Latin words
        bn = "".join(LETTER_BN.get(ch.lower(), "") for ch in word)
    if suffix.startswith("-"):
        suffix = suffix[1:]
    return f"{bn}{suffix}"


def normalize_bangla_for_tts(text: str) -> str:
    """Convert Bangla/ASCII digits and Latin tech terms into speakable Bangla words."""
    # Convert numbers (with optional commas, decimals, and Bangla suffixes like টি, টা, শে, -এর)
    text = re.sub(
        r"([০-৯0-9]+(?:,[০-৯0-9]+)*(?:\.[০-৯0-9]+)?)(-?(?:এর|টি|টা|জন|শে|ই|রা|লা|ঠা|তম))?",
        _replace_number,
        text,
    )
    # Convert English/Latin tokens (with optional Bangla suffix like Folio-র)
    text = re.sub(r"\b([A-Za-z][A-Za-z0-9]*)(-?[অ-হ\u09BE-\u09CD]+)?", _replace_latin, text)
    # Replace hyphens between Bangla words with space so VITS doesn't stumble
    text = text.replace("-", " ")
    return " ".join(text.split())
