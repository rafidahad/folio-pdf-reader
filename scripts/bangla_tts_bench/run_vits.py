#!/usr/bin/env python3
"""Benchmark Bangladeshi VITS (EMTIAZZ/bangladeshi-bangla-tts-vits) on a Bangla document."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import torch
from huggingface_hub import hf_hub_download

from bangla_norm import normalize_bangla_for_tts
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

REPO_ID = "EMTIAZZ/bangladeshi-bangla-tts-vits"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/bangla_tts_bench/passages.json")
    ap.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    ap.add_argument("--normalize", action="store_true", help="Apply lightweight Bangla numeral & Latin normalizer")
    ap.add_argument("--out-wav", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    use_cuda = args.device == "cuda" and torch.cuda.is_available()
    data = json.loads(Path(args.passages).read_text(encoding="utf-8"))
    passages = [p["text"] for p in data["passages"]]

    t_dl0 = time.perf_counter()
    model_path = hf_hub_download(REPO_ID, "pytorch_model.pth")
    config_path = hf_hub_download(REPO_ID, "config.json")
    dl_s = time.perf_counter() - t_dl0
    disk_mb = dir_size_mb([Path(model_path).resolve(), Path(config_path).resolve()])

    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    from TTS.utils.synthesizer import Synthesizer

    sampler = HardwareSampler(interval_s=0.12, use_gpu=use_cuda)
    sampler.start()
    t_load0 = time.perf_counter()
    synth = Synthesizer(
        tts_checkpoint=model_path,
        tts_config_path=config_path,
        use_cuda=use_cuda,
    )
    if use_cuda:
        torch.cuda.synchronize()
    load_s = time.perf_counter() - t_load0
    loaded_rss_mib = round(_read_proc_rss_mib(os.getpid()), 1)
    loaded_vram_mib = round(query_gpu_metrics(os.getpid())["proc_vram_mib"], 1) if use_cuda else 0.0
    sr = int(synth.output_sample_rate)

    clips: list[np.ndarray] = []
    per_passage: list[dict] = []
    t_synth0 = time.perf_counter()
    for idx, text in enumerate(passages):
        spoken_text = normalize_bangla_for_tts(text) if args.normalize else text
        t0 = time.perf_counter()
        wav = synth.tts(spoken_text)
        if use_cuda:
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        arr = np.asarray(wav, dtype=np.float32).reshape(-1)
        dur = arr.size / float(sr)
        clips.append(arr)
        per_passage.append({
            "index": idx,
            "chars": len(text),
            "gen_s": round(dt, 3),
            "audio_s": round(dur, 3),
            "rtf": round(dt / max(dur, 1e-6), 3),
        })
        print(f"[VITS/{args.device}] [{idx+1:02d}/{len(passages)}] {dt:.2f}s -> {dur:.2f}s audio (RTF {dt/max(dur,1e-6):.3f})")

    total_gen_s = time.perf_counter() - t_synth0
    hw = sampler.stop()
    cuda_stats = torch_cuda_stats() if use_cuda else {"torch_vram_alloc_mib": 0.0, "torch_vram_max_alloc_mib": 0.0, "torch_vram_max_reserved_mib": 0.0}

    full_wav = concat_with_pauses(clips, sr, pause_s=0.30)
    write_wav_pcm16(args.out_wav, full_wav, sr)
    diag = audio_diagnostics(full_wav, sr)
    raw_audio_s = sum(p["audio_s"] for p in per_passage)
    total_chars = sum(len(t) for t in passages)

    result = {
        "model_key": f"vits_{args.device}",
        "model_name": f"Bangladeshi VITS ({args.device.upper()})",
        "repo_id": REPO_ID,
        "device": "cuda" if use_cuda else "cpu",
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
        "rtf": round(total_gen_s / max(raw_audio_s, 1e-6), 3),
        "chars_per_sec": round(total_chars / max(total_gen_s, 1e-6), 1),
        "hardware": {**hw, **cuda_stats},
        "audio": diag,
        "out_wav": args.out_wav,
        "per_passage": per_passage,
    }
    save_result(args.out_json, result)
    print(f"DONE VITS/{args.device}: gen={total_gen_s:.2f}s, audio={raw_audio_s:.2f}s, RTF={result['rtf']}, peak_RSS={hw['peak_rss_mib']} MiB, peak_VRAM={hw['peak_proc_vram_mib']} MiB")


if __name__ == "__main__":
    main()
