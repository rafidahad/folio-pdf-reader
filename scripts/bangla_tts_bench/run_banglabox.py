#!/usr/bin/env python3
"""Benchmark BanglaBox (Chatterbox + LoRA, EMTIAZZ/banglabox-bangladeshi-bangla-tts)."""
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
from huggingface_hub import snapshot_download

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

REPO_ID = "EMTIAZZ/banglabox-bangladeshi-bangla-tts"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/bangla_tts_bench/passages.json")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    ap.add_argument("--ref-voice", default="voices/reference_merged.wav")
    ap.add_argument("--out-wav", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    use_cuda = args.device == "cuda" and torch.cuda.is_available()
    device = "cuda" if use_cuda else "cpu"
    data = json.loads(Path(args.passages).read_text(encoding="utf-8"))
    passages = [p["text"] for p in data["passages"]]

    kit_dir = Path(".bangla_bench/models/banglabox").resolve()
    kit_dir.mkdir(parents=True, exist_ok=True)

    t_dl0 = time.perf_counter()
    snapshot_download(
        repo_id=REPO_ID,
        local_dir=str(kit_dir),
        allow_patterns=["checkpoint/*", "inference/*", "pretrained_models/*", "voices/*"],
    )
    dl_s = time.perf_counter() - t_dl0

    # BanglaTTS expects root/pretrained_models, root/adapter, root/NEW_VOCAB_SIZE.txt
    adapter_link = kit_dir / "adapter"
    if not adapter_link.exists():
        adapter_link.symlink_to(kit_dir / "checkpoint" / "adapter")
    vocab_link = kit_dir / "NEW_VOCAB_SIZE.txt"
    if not vocab_link.exists():
        vocab_link.symlink_to(kit_dir / "checkpoint" / "NEW_VOCAB_SIZE.txt")

    disk_mb = dir_size_mb([kit_dir / "pretrained_models", kit_dir / "checkpoint"])
    ref_wav = str(kit_dir / args.ref_voice)

    sys.path.insert(0, str(kit_dir / "inference"))
    import perth  # type: ignore
    if getattr(perth, "PerthImplicitWatermarker", None) is None:
        perth.PerthImplicitWatermarker = perth.DummyWatermarker
    from infer import BanglaTTS  # type: ignore

    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    sampler = HardwareSampler(interval_s=0.15, use_gpu=use_cuda)
    sampler.start()
    t_load0 = time.perf_counter()
    tts = BanglaTTS(root=str(kit_dir), device=device, apply_grapheme_fix=True)
    if use_cuda:
        torch.cuda.synchronize()
    load_s = time.perf_counter() - t_load0
    loaded_rss_mib = round(_read_proc_rss_mib(os.getpid()), 1)
    loaded_vram_mib = round(query_gpu_metrics(os.getpid())["proc_vram_mib"], 1) if use_cuda else 0.0
    sr = int(tts.sr)

    clips: list[np.ndarray] = []
    per_passage: list[dict] = []
    t_synth0 = time.perf_counter()
    for idx, text in enumerate(passages):
        t0 = time.perf_counter()
        wav, out_sr = tts.tts(text, ref_wav, trim=True, best_of=1)
        if use_cuda:
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        arr = np.asarray(wav, dtype=np.float32).reshape(-1)
        dur = arr.size / float(out_sr)
        clips.append(arr)
        per_passage.append({
            "index": idx,
            "chars": len(text),
            "gen_s": round(dt, 3),
            "audio_s": round(dur, 3),
            "rtf": round(dt / max(dur, 1e-6), 3),
        })
        print(f"[BanglaBox/{device}] [{idx+1:02d}/{len(passages)}] {dt:.2f}s -> {dur:.2f}s audio (RTF {dt/max(dur,1e-6):.3f})")

    total_gen_s = time.perf_counter() - t_synth0
    hw = sampler.stop()
    cuda_stats = torch_cuda_stats() if use_cuda else {"torch_vram_alloc_mib": 0.0, "torch_vram_max_alloc_mib": 0.0, "torch_vram_max_reserved_mib": 0.0}

    full_wav = concat_with_pauses(clips, sr, pause_s=0.28)
    write_wav_pcm16(args.out_wav, full_wav, sr)
    diag = audio_diagnostics(full_wav, sr)
    raw_audio_s = sum(p["audio_s"] for p in per_passage)
    total_chars = sum(len(t) for t in passages)

    result = {
        "model_key": f"banglabox_{device}",
        "model_name": f"BanglaBox Chatterbox LoRA ({device.upper()})",
        "repo_id": REPO_ID,
        "device": device,
        "voice_cloning": True,
        "ref_voice": args.ref_voice,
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
    print(f"DONE BanglaBox/{device}: gen={total_gen_s:.2f}s, audio={raw_audio_s:.2f}s, RTF={result['rtf']}, peak_RSS={hw['peak_rss_mib']} MiB, peak_VRAM={hw['peak_proc_vram_mib']} MiB")


if __name__ == "__main__":
    main()
