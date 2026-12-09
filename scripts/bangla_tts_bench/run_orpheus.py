#!/usr/bin/env python3
"""Benchmark Orpheus Bangla 3B (EMTIAZZ/bangladeshi-bangla-tts-orpheus-3b-high-data + unsloth/orpheus-3b-0.1-pretrained)."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import torch
from huggingface_hub import hf_hub_download, snapshot_download
from peft import PeftModel
from snac import SNAC
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from monitor import (
    HardwareSampler,
    _read_proc_rss_mib,
    audio_diagnostics,
    concat_with_pauses,
    dir_size_mb,
    query_gpu_metrics,
    save_result,
    torch_cuda_stats,
    write_wav_pcm16,
)

BASE_MODEL = "unsloth/orpheus-3b-0.1-pretrained"
LORA_ADAPTER = "EMTIAZZ/bangladeshi-bangla-tts-orpheus-3b-high-data"
SNAC_REPO = "hubertsiuzdak/snac_24khz"

TOKENISER_LENGTH = 128256
END_OF_TEXT = 128009
START_OF_SPEECH = TOKENISER_LENGTH + 1   # 128257
END_OF_SPEECH = TOKENISER_LENGTH + 2     # 128258
START_OF_HUMAN = TOKENISER_LENGTH + 3    # 128259
END_OF_HUMAN = TOKENISER_LENGTH + 4      # 128260
PAD_TOKEN = TOKENISER_LENGTH + 7         # 128263


def decode_snac_tokens(out_ids: torch.Tensor, snac_model: SNAC, snac_device: str) -> np.ndarray:
    idx = (out_ids == START_OF_SPEECH).nonzero(as_tuple=True)
    cropped = out_ids[:, idx[1][-1].item() + 1 :] if len(idx[1]) > 0 else out_ids
    row = cropped[0][cropped[0] != END_OF_SPEECH]
    row = row[: (len(row) // 7) * 7]
    codes = [t.item() - 128266 for t in row]
    if len(codes) < 7:
        return np.zeros(0, dtype=np.float32)

    l1, l2, l3 = [], [], []
    for j in range(len(codes) // 7):
        c0 = codes[7 * j]
        c1 = codes[7 * j + 1] - 4096
        c2 = codes[7 * j + 2] - 8192
        c3 = codes[7 * j + 3] - 12288
        c4 = codes[7 * j + 4] - 16384
        c5 = codes[7 * j + 5] - 20480
        c6 = codes[7 * j + 6] - 24576
        # Guard against out-of-range codec tokens
        if not (0 <= c0 < 4096 and 0 <= c1 < 4096 and 0 <= c4 < 4096 and all(0 <= x < 4096 for x in (c2, c3, c5, c6))):
            continue
        l1.append(c0)
        l2.append(c1)
        l2.append(c4)
        l3.extend([c2, c3, c5, c6])

    if not l1:
        return np.zeros(0, dtype=np.float32)

    with torch.no_grad():
        audio = snac_model.decode([
            torch.tensor(l1, dtype=torch.long).unsqueeze(0).to(snac_device),
            torch.tensor(l2, dtype=torch.long).unsqueeze(0).to(snac_device),
            torch.tensor(l3, dtype=torch.long).unsqueeze(0).to(snac_device),
        ])
    return audio.detach().squeeze().cpu().float().numpy()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/bangla_tts_bench/passages.json")
    ap.add_argument("--quant", choices=["4bit", "8bit", "fp16"], default="4bit")
    ap.add_argument("--out-wav", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    use_cuda = torch.cuda.is_available()
    data = json.loads(Path(args.passages).read_text(encoding="utf-8"))
    passages = [p["text"] for p in data["passages"]]

    adapter_dir = Path(".bangla_bench/models/orpheus_adapter").resolve()
    adapter_dir.mkdir(parents=True, exist_ok=True)

    t_dl0 = time.perf_counter()
    # Download ONLY root adapter_config.json + adapter_model.safetensors (skip duplicate checkpoint folders!)
    base_dir = snapshot_download(repo_id=BASE_MODEL)
    hf_hub_download(LORA_ADAPTER, "adapter_config.json", local_dir=str(adapter_dir))
    hf_hub_download(LORA_ADAPTER, "adapter_model.safetensors", local_dir=str(adapter_dir))
    snac_dir = snapshot_download(repo_id=SNAC_REPO)
    dl_s = time.perf_counter() - t_dl0

    disk_mb = dir_size_mb([Path(base_dir), adapter_dir, Path(snac_dir)])

    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    sampler = HardwareSampler(interval_s=0.15, use_gpu=use_cuda)
    sampler.start()
    t_load0 = time.perf_counter()

    tokenizer = AutoTokenizer.from_pretrained(base_dir)
    load_kwargs: dict = {"low_cpu_mem_usage": True, "torch_dtype": torch.float16}
    if use_cuda and args.quant == "4bit":
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        load_kwargs["device_map"] = {"": 0}
    elif use_cuda and args.quant == "8bit":
        load_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True)
        load_kwargs["device_map"] = {"": 0}
    else:
        load_kwargs["device_map"] = "auto" if use_cuda else None

    model = AutoModelForCausalLM.from_pretrained(base_dir, **load_kwargs)
    # Match fine-tuning vocab (156940 vs base 156939); mean_resizing=False avoids 1.8 GB temp covariance alloc
    model.resize_token_embeddings(156940, mean_resizing=False)
    if use_cuda:
        torch.cuda.empty_cache()
    model = PeftModel.from_pretrained(model, str(adapter_dir))
    model.eval()

    snac_device = "cuda" if use_cuda else "cpu"
    snac_model = SNAC.from_pretrained(snac_dir).to(snac_device).eval()

    if use_cuda:
        torch.cuda.synchronize()
    load_s = time.perf_counter() - t_load0
    loaded_rss_mib = round(_read_proc_rss_mib(os.getpid()), 1)
    loaded_vram_mib = round(query_gpu_metrics(os.getpid())["proc_vram_mib"], 1) if use_cuda else 0.0
    sr = 24000
    device = next(model.parameters()).device

    clips: list[np.ndarray] = []
    per_passage: list[dict] = []
    t_synth0 = time.perf_counter()
    for idx, text in enumerate(passages):
        t0 = time.perf_counter()
        input_ids = tokenizer(text, return_tensors="pt").input_ids
        ids = torch.cat([
            torch.tensor([[START_OF_HUMAN]]),
            input_ids,
            torch.tensor([[END_OF_TEXT, END_OF_HUMAN]]),
        ], dim=1).to(device)
        with torch.no_grad():
            out = model.generate(
                ids,
                attention_mask=torch.ones_like(ids),
                max_new_tokens=1500,
                do_sample=True,
                temperature=0.6,
                top_p=0.95,
                repetition_penalty=1.1,
                eos_token_id=END_OF_SPEECH,
                pad_token_id=PAD_TOKEN,
            )
        arr = decode_snac_tokens(out, snac_model, snac_device)
        if use_cuda:
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        dur = arr.size / float(sr)
        clips.append(arr)
        per_passage.append({
            "index": idx,
            "chars": len(text),
            "gen_tokens": int(out.shape[1] - ids.shape[1]),
            "gen_s": round(dt, 3),
            "audio_s": round(dur, 3),
            "rtf": round(dt / max(dur, 1e-6), 3) if dur > 0 else 999.0,
        })
        print(f"[Orpheus-3B/{args.quant}] [{idx+1:02d}/{len(passages)}] {dt:.2f}s ({per_passage[-1]['gen_tokens']} tok) -> {dur:.2f}s audio (RTF {per_passage[-1]['rtf']:.3f})")

    total_gen_s = time.perf_counter() - t_synth0
    hw = sampler.stop()
    cuda_stats = torch_cuda_stats() if use_cuda else {"torch_vram_alloc_mib": 0.0, "torch_vram_max_alloc_mib": 0.0, "torch_vram_max_reserved_mib": 0.0}

    full_wav = concat_with_pauses(clips, sr, pause_s=0.30)
    write_wav_pcm16(args.out_wav, full_wav, sr)
    diag = audio_diagnostics(full_wav, sr)
    raw_audio_s = sum(p["audio_s"] for p in per_passage)
    total_chars = sum(len(t) for t in passages)

    result = {
        "model_key": f"orpheus_3b_{args.quant}",
        "model_name": f"Orpheus Bangla 3B ({args.quant.upper()} GPU)",
        "repo_id": f"{LORA_ADAPTER} + {BASE_MODEL}",
        "device": f"cuda ({args.quant})" if use_cuda else "cpu",
        "voice_cloning": False,
        "disk_mb": disk_mb,
        "download_s": round(dl_s, 2),
        "load_time_s": round(load_s, 2),
        "loaded_rss_mib": loaded_rss_mib,
        "loaded_vram_mib": loaded_vram_mib,
        "ttfa_s": per_passage[0]["gen_s"] if per_passage else 0.0,
        "total_gen_s": round(total_gen_s, 2),
        "raw_audio_s": round(raw_audio_s, 2),
        "full_wav_duration_s": diag["duration_s"],
        "rtf": round(total_gen_s / max(raw_audio_s, 1e-6), 3) if raw_audio_s > 0 else 999.0,
        "chars_per_sec": round(total_chars / max(total_gen_s, 1e-6), 1),
        "hardware": {**hw, **cuda_stats},
        "audio": diag,
        "out_wav": args.out_wav,
        "per_passage": per_passage,
    }
    save_result(args.out_json, result)
    print(f"DONE Orpheus-3B/{args.quant}: gen={total_gen_s:.2f}s, audio={raw_audio_s:.2f}s, RTF={result['rtf']}, peak_RSS={hw['peak_rss_mib']} MiB, peak_VRAM={hw['peak_proc_vram_mib']} MiB")


if __name__ == "__main__":
    main()
