#!/usr/bin/env python3
"""Read any Bangla document (.md, .txt, .docx, .pdf) using any of the 5 benchmarked Bangla TTS models.

Examples:
    .venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model vits --device cpu
    .venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model banglabox
    .venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model xtts
    .venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model indicf5 --ref-audio <wav> --ref-text "<bangla>"
    .venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model orpheus --quant 4bit
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from folio.book import Book  # noqa: E402

BENCH_DIR = ROOT / "scripts" / "bangla_tts_bench"
VENV_MODERN = ROOT / ".bangla_bench" / "venv_modern" / "bin" / "python"
VENV_COQUI = ROOT / ".bangla_bench" / "venv_coqui" / "bin" / "python"


def extract_passages(doc_path: Path) -> list[dict]:
    book = Book(doc_path)
    try:
        passages = []
        for pg in range(len(book.doc)):
            for idx, pas in enumerate(book.layout(pg).passages(pg)):
                passages.append({"page": pg, "index": idx, "text": pas.text})
        return passages
    finally:
        book.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Read a Bangla document aloud to WAV using local Bangla TTS models.")
    ap.add_argument("document", help="Path to Bangla .md, .txt, .docx, or .pdf file")
    ap.add_argument("--model", choices=["vits", "banglabox", "xtts", "indicf5", "orpheus"], required=True)
    ap.add_argument("--device", choices=["cpu", "cuda"], default=None)
    ap.add_argument("--quant", choices=["4bit", "8bit", "fp16"], default="4bit", help="Orpheus 3B quantization mode")
    ap.add_argument("--ref-audio", default=None, help="Reference WAV for voice-cloning models (BanglaBox / IndicF5)")
    ap.add_argument("--ref-text", default=None, help="Transcript of reference WAV (required for IndicF5)")
    ap.add_argument("--normalize", action="store_true", help="Apply lightweight Bangla numeral & Latin normalizer (recommended for VITS)")
    ap.add_argument("--out-wav", default=None, help="Output WAV path")
    ap.add_argument("--out-json", default=None, help="Output benchmark metrics JSON path")
    args = ap.parse_args()

    doc_path = Path(args.document).resolve()
    if not doc_path.is_file():
        sys.exit(f"Document not found: {doc_path}")

    passages = extract_passages(doc_path)
    if not passages:
        sys.exit(f"No readable passages extracted from {doc_path}")
    print(f"Extracted {len(passages)} passages ({sum(len(p['text']) for p in passages)} chars) from {doc_path.name}")

    out_dir = ROOT / "output" / "bangla_tts_bench"
    out_wav = Path(args.out_wav) if args.out_wav else out_dir / "audio" / f"{doc_path.stem}_{args.model}.wav"
    out_json = Path(args.out_json) if args.out_json else out_dir / "results" / f"{doc_path.stem}_{args.model}.json"

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump({
            "source_document": str(doc_path),
            "total_passages": len(passages),
            "total_chars": sum(len(p["text"]) for p in passages),
            "passages": passages,
        }, tf, ensure_ascii=False, indent=2)
        passages_json = Path(tf.name)

    env = os.environ.copy()
    env.setdefault("HF_HOME", str(ROOT / ".bangla_bench" / "hf_cache"))

    try:
        if args.model == "vits":
            device = args.device or "cpu"
            cmd = [str(VENV_COQUI), str(BENCH_DIR / "run_vits.py"), "--passages", str(passages_json),
                   "--device", device, "--out-wav", str(out_wav), "--out-json", str(out_json)]
            if args.normalize:
                cmd.append("--normalize")
        elif args.model == "xtts":
            device = args.device or "cuda"
            cmd = [str(VENV_COQUI), str(BENCH_DIR / "run_xtts.py"), "--passages", str(passages_json),
                   "--device", device, "--out-wav", str(out_wav), "--out-json", str(out_json)]
        elif args.model == "banglabox":
            device = args.device or "cuda"
            cmd = [str(VENV_MODERN), str(BENCH_DIR / "run_banglabox.py"), "--passages", str(passages_json),
                   "--device", device, "--out-wav", str(out_wav), "--out-json", str(out_json)]
            if args.ref_audio:
                cmd.extend(["--ref-voice", args.ref_audio])
        elif args.model == "indicf5":
            device = args.device or "cuda"
            if not args.ref_audio or not args.ref_text:
                sys.exit("IndicF5 requires --ref-audio and --ref-text")
            cmd = [str(VENV_MODERN), str(BENCH_DIR / "run_indicf5.py"), "--passages", str(passages_json),
                   "--device", device, "--ref-audio", args.ref_audio, "--ref-text", args.ref_text,
                   "--out-wav", str(out_wav), "--out-json", str(out_json)]
        elif args.model == "orpheus":
            cmd = [str(VENV_MODERN), str(BENCH_DIR / "run_orpheus.py"), "--passages", str(passages_json),
                   "--quant", args.quant, "--out-wav", str(out_wav), "--out-json", str(out_json)]
        else:
            sys.exit(f"Unsupported model: {args.model}")

        subprocess.run(cmd, cwd=str(ROOT), env=env, check=True)
    finally:
        passages_json.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
