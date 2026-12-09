#!/usr/bin/env python3
"""Benchmark Bangladeshi XTTS v2 (EMTIAZZ/bangladeshi-bangla-tts-xtts-v2-checkpoints, step 406k)."""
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

REPO_ID = "EMTIAZZ/bangladeshi-bangla-tts-xtts-v2-checkpoints"
CKPT_FILE = "checkpoint_406000.pth"

INFERENCE_PARAMS = dict(
    temperature=0.1,
    length_penalty=1.0,
    repetition_penalty=10.0,
    top_k=10,
    top_p=0.3,
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", default="output/bangla_tts_bench/passages.json")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    ap.add_argument("--out-wav", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    use_cuda = args.device == "cuda" and torch.cuda.is_available()
    device = "cuda" if use_cuda else "cpu"
    data = json.loads(Path(args.passages).read_text(encoding="utf-8"))
    passages = [p["text"] for p in data["passages"]]

    stage_dir = Path(".bangla_bench/models/xtts_v2").resolve()
    stage_dir.mkdir(parents=True, exist_ok=True)

    t_dl0 = time.perf_counter()
    ckpt_src = hf_hub_download(REPO_ID, CKPT_FILE)
    cfg_src = hf_hub_download(REPO_ID, "config.json")
    vocab_src = hf_hub_download(REPO_ID, "vocab.json")
    ref_src = hf_hub_download(REPO_ID, "reference_audio.wav")
    dl_s = time.perf_counter() - t_dl0

    # Stage clean filenames expected by Xtts.load_checkpoint
    for dst_name, src in [
        ("model.pth", ckpt_src),
        ("config.json", cfg_src),
        ("vocab.json", vocab_src),
        ("reference_audio.wav", ref_src),
    ]:
        dst = stage_dir / dst_name
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(Path(src).resolve())

    disk_mb = dir_size_mb([Path(ckpt_src).resolve(), Path(cfg_src).resolve(), Path(vocab_src).resolve(), Path(ref_src).resolve()])

    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    if use_cuda:
        torch.cuda.reset_peak_memory_stats()

    sampler = HardwareSampler(interval_s=0.15, use_gpu=use_cuda)
    sampler.start()
    t_load0 = time.perf_counter()
    config = XttsConfig()
    config.load_json(str(stage_dir / "config.json"))
    model = Xtts.init_from_config(config)
    model.load_checkpoint(
        config,
        checkpoint_dir=str(stage_dir),
        checkpoint_path=str(stage_dir / "model.pth"),
        vocab_path=str(stage_dir / "vocab.json"),
        use_deepspeed=False,
        eval=True,
    )
    model.to(device)
    model.eval()
    gpt_cond_latent, speaker_embedding = model.get_conditioning_latents(
        audio_path=str(stage_dir / "reference_audio.wav"),
        gpt_cond_len=config.gpt_cond_len,
        max_ref_length=config.max_ref_len,
        sound_norm_refs=config.sound_norm_refs,
    )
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
        # Official EMTIAZZ inference.py uses language="en" to bypass XTTS tokenizer preprocessing
        with torch.no_grad():
            out = model.inference(
                text=text,
                language="en",
                gpt_cond_latent=gpt_cond_latent,
                speaker_embedding=speaker_embedding,
                **INFERENCE_PARAMS,
            )
        if use_cuda:
            torch.cuda.synchronize()
        dt = time.perf_counter() - t0
        arr = np.asarray(out["wav"], dtype=np.float32).reshape(-1)
        dur = arr.size / float(sr)
        clips.append(arr)
        per_passage.append({
            "index": idx,
            "chars": len(text),
            "gen_s": round(dt, 3),
            "audio_s": round(dur, 3),
            "rtf": round(dt / max(dur, 1e-6), 3),
        })
        print(f"[XTTS-v2/{device}] [{idx+1:02d}/{len(passages)}] {dt:.2f}s -> {dur:.2f}s audio (RTF {dt/max(dur,1e-6):.3f})")

    total_gen_s = time.perf_counter() - t_synth0
    hw = sampler.stop()
    cuda_stats = torch_cuda_stats() if use_cuda else {"torch_vram_alloc_mib": 0.0, "torch_vram_max_alloc_mib": 0.0, "torch_vram_max_reserved_mib": 0.0}

    full_wav = concat_with_pauses(clips, sr, pause_s=0.30)
    write_wav_pcm16(args.out_wav, full_wav, sr)
    diag = audio_diagnostics(full_wav, sr)
    raw_audio_s = sum(p["audio_s"] for p in per_passage)
    total_chars = sum(len(t) for t in passages)

    result = {
        "model_key": f"xtts_v2_{device}",
        "model_name": f"Bangladeshi XTTS v2 ({device.upper()})",
        "repo_id": f"{REPO_ID} ({CKPT_FILE})",
        "device": device,
        "voice_cloning": True,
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
    print(f"DONE XTTS-v2/{device}: gen={total_gen_s:.2f}s, audio={raw_audio_s:.2f}s, RTF={result['rtf']}, peak_RSS={hw['peak_rss_mib']} MiB, peak_VRAM={hw['peak_proc_vram_mib']} MiB")


if __name__ == "__main__":
    main()
