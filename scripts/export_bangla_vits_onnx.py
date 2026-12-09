#!/usr/bin/env python3
"""Export EMTIAZZ/bangladeshi-bangla-tts-vits to a lightweight ONNX model for Folio."""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")


def main() -> None:
    from huggingface_hub import hf_hub_download
    from TTS.utils.synthesizer import Synthesizer

    repo = "EMTIAZZ/bangladeshi-bangla-tts-vits"
    ckpt = hf_hub_download(repo, "pytorch_model.pth")
    cfg = hf_hub_download(repo, "config.json")

    synth = Synthesizer(tts_checkpoint=ckpt, tts_config_path=cfg, use_cuda=False)
    model = synth.tts_model
    tok = model.tokenizer

    out_dir = Path("voices/bangla")
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / "bangladeshi-vits.onnx"
    meta_path = out_dir / "bangladeshi-vits.json"

    model.export_onnx(output_path=str(onnx_path), verbose=False)

    meta = {
        "name": "Bangladeshi VITS",
        "source_repo": repo,
        "license": "Apache-2.0",
        "sample_rate": int(synth.output_sample_rate),
        "add_blank": bool(tok.add_blank),
        "use_eos_bos": bool(tok.use_eos_bos),
        "pad_id": int(tok.characters.pad_id),
        "blank_id": int(tok.characters.blank_id),
        "bos_id": int(tok.characters.bos_id) if tok.characters.bos_id is not None else None,
        "eos_id": int(tok.characters.eos_id) if tok.characters.eos_id is not None else None,
        "noise_scale": float(model.inference_noise_scale),
        "length_scale": float(model.length_scale),
        "noise_scale_dp": float(model.inference_noise_scale_dp),
        "char_to_id": {k: int(v) for k, v in tok.characters._char_to_id.items()},
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Exported ONNX: {onnx_path} ({onnx_path.stat().st_size / 1e6:.2f} MB)")
    print(f"Exported meta: {meta_path} ({meta_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
