#!/usr/bin/env python3
"""Benchmark IndicF5 Bangla (Aditya02/IndicF5 open mirror of ai4bharat/IndicF5 + optional Bangladeshi ckpt)."""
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

REPO_ID = "Aditya02/IndicF5"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/bangla_tts_bench/passages.json")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    ap.add_argument("--ref-audio", required=True, help="Bangladeshi Bangla reference WAV path")
    ap.add_argument("--ref-text", required=True, help="Exact Bangla transcript of --ref-audio")
    ap.add_argument("--out-wav", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    use_cuda = args.device == "cuda" and torch.cuda.is_available()
    device = "cuda" if use_cuda else "cpu"
    data = json.loads(Path(args.passages).read_text(encoding="utf-8"))
    passages = [p["text"] for p in data["passages"]]

    repo_dir = Path(".bangla_bench/models/indicf5").resolve()
    repo_dir.mkdir(parents=True, exist_ok=True)

    t_dl0 = time.perf_counter()
    snapshot_download(
        repo_id=REPO_ID,
        local_dir=str(repo_dir),
        allow_patterns=["model.safetensors", "config.json", "model.py", "checkpoints/vocab.txt", "f5_tts/*"],
    )
    dl_s = time.perf_counter() - t_dl0
    disk_mb = dir_size_mb([repo_dir / "model.safetensors", repo_dir / "checkpoints"])

    sys.path.insert(0, str(repo_dir))
    from f5_tts.infer.utils_infer import (
        hop_length,
        infer_process,
        load_vocoder,
        n_fft,
        n_mel_channels,
        ode_method,
        preprocess_ref_audio_text,
        target_sample_rate,
        win_length,
    )
    from f5_tts.model import CFM, DiT
    from f5_tts.model.utils import get_tokenizer
    from safetensors.torch import load_file

    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    sampler = HardwareSampler(interval_s=0.15, use_gpu=use_cuda)
    sampler.start()
    t_load0 = time.perf_counter()

    vocoder = load_vocoder(vocoder_name="vocos", is_local=False, device="cpu")
    vocab_char_map, vocab_size = get_tokenizer(str(repo_dir / "checkpoints" / "vocab.txt"), "custom")
    ema_model = CFM(
        transformer=DiT(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512, conv_layers=4, text_num_embeds=vocab_size, mel_dim=n_mel_channels),
        mel_spec_kwargs=dict(
            n_fft=n_fft,
            hop_length=hop_length,
            win_length=win_length,
            n_mel_channels=n_mel_channels,
            target_sample_rate=target_sample_rate,
            mel_spec_type="vocos",
        ),
        odeint_kwargs=dict(method=ode_method),
        vocab_char_map=vocab_char_map,
    )
    state_dict = load_file(str(repo_dir / "model.safetensors"), device="cpu")
    ema_sd = {}
    voc_sd = {}
    for k, v in state_dict.items():
        if k.startswith("ema_model._orig_mod."):
            ema_sd[k.replace("ema_model._orig_mod.", "")] = v
        elif k.startswith("ema_model."):
            ema_sd[k.replace("ema_model.", "")] = v
        elif k.startswith("vocoder._orig_mod."):
            voc_sd[k.replace("vocoder._orig_mod.", "")] = v
        elif k.startswith("vocoder."):
            voc_sd[k.replace("vocoder.", "")] = v
    missing, unexpected = ema_model.load_state_dict(ema_sd, strict=False)
    print(f"[IndicF5] loaded ema_model: {len(ema_sd)} keys (missing={len(missing)}, unexpected={len(unexpected)})")
    if voc_sd:
        vocoder.load_state_dict(voc_sd, strict=False)
    ema_model.to(device).eval()
    vocoder.to(device).eval()
    del state_dict, ema_sd, voc_sd

    ref_audio_proc, ref_text_proc = preprocess_ref_audio_text(args.ref_audio, args.ref_text)
    if use_cuda:
        torch.cuda.synchronize()
    load_s = time.perf_counter() - t_load0
    loaded_rss_mib = round(_read_proc_rss_mib(os.getpid()), 1)
    loaded_vram_mib = round(query_gpu_metrics(os.getpid())["proc_vram_mib"], 1) if use_cuda else 0.0
    sr = 24000

    clips: list[np.ndarray] = []
    per_passage: list[dict] = []
    t_synth0 = time.perf_counter()
    for idx, text in enumerate(passages):
        t0 = time.perf_counter()
        with torch.no_grad():
            wav, out_sr, _ = infer_process(
                ref_audio_proc,
                ref_text_proc,
                text,
                ema_model,
                vocoder,
                mel_spec_type="vocos",
                speed=1.0,
                device=device,
            )
        if use_cuda:
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        sr = int(out_sr)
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
        print(f"[IndicF5/{device}] [{idx+1:02d}/{len(passages)}] {dt:.2f}s -> {dur:.2f}s audio (RTF {dt/max(dur,1e-6):.3f})")

    total_gen_s = time.perf_counter() - t_synth0
    hw = sampler.stop()
    cuda_stats = torch_cuda_stats() if use_cuda else {"torch_vram_alloc_mib": 0.0, "torch_vram_max_alloc_mib": 0.0, "torch_vram_max_reserved_mib": 0.0}

    full_wav = concat_with_pauses(clips, sr, pause_s=0.30)
    write_wav_pcm16(args.out_wav, full_wav, sr)
    diag = audio_diagnostics(full_wav, sr)
    raw_audio_s = sum(p["audio_s"] for p in per_passage)
    total_chars = sum(len(t) for t in passages)

    result = {
        "model_key": f"indicf5_{device}",
        "model_name": f"IndicF5 Bangla ({device.upper()})",
        "repo_id": f"{REPO_ID} (ai4bharat/IndicF5 weights)",
        "device": device,
        "voice_cloning": True,
        "ref_audio": args.ref_audio,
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
    print(f"DONE IndicF5/{device}: gen={total_gen_s:.2f}s, audio={raw_audio_s:.2f}s, RTF={result['rtf']}, peak_RSS={hw['peak_rss_mib']} MiB, peak_VRAM={hw['peak_proc_vram_mib']} MiB")


if __name__ == "__main__":
    main()
