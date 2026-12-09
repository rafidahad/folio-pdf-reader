"""Hardware profiling and audio telemetry utilities for Bangla TTS benchmarking."""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np


def _read_proc_rss_mib(pid: int) -> float:
    try:
        with open(f"/proc/{pid}/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


def _read_proc_cpu_ticks(pid: int) -> tuple[int, int]:
    """Return (utime + stime ticks, total system ticks)."""
    proc_ticks = 0
    sys_ticks = 0
    try:
        with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as fh:
            content = fh.read()
            rparen = content.rfind(")")
            fields = content[rparen + 2 :].split()
            proc_ticks = int(fields[11]) + int(fields[12])
    except (OSError, ValueError, IndexError):
        pass
    try:
        with open("/proc/stat", "r", encoding="utf-8") as fh:
            parts = fh.readline().split()[1:]
            sys_ticks = sum(int(x) for x in parts)
    except (OSError, ValueError):
        pass
    return proc_ticks, sys_ticks


def query_gpu_metrics(pid: int) -> dict[str, float]:
    """Query GPU VRAM for this PID, total GPU VRAM, utilization %, power W, temp C."""
    out = {
        "proc_vram_mib": 0.0,
        "total_vram_used_mib": 0.0,
        "gpu_util_pct": 0.0,
        "gpu_power_w": 0.0,
        "gpu_temp_c": 0.0,
    }
    try:
        r = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=memory.used,utilization.gpu,power.draw,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            parts = [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 4:
                out["total_vram_used_mib"] = float(parts[0])
                out["gpu_util_pct"] = float(parts[1])
                out["gpu_power_w"] = float(parts[2])
                out["gpu_temp_c"] = float(parts[3])
    except Exception:
        pass

    try:
        r = subprocess.run(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,used_gpu_memory",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if r.returncode == 0:
            for line in r.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2 and parts[0].isdigit() and int(parts[0]) == pid:
                    out["proc_vram_mib"] = float(parts[1])
                    break
    except Exception:
        pass
    return out


class HardwareSampler:
    """Background hardware monitor sampling RSS, CPU%, and GPU VRAM/util/power."""

    def __init__(self, interval_s: float = 0.15, use_gpu: bool = True):
        self.pid = os.getpid()
        self.interval_s = interval_s
        self.use_gpu = use_gpu
        self.ncpu = os.cpu_count() or 1
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.samples: list[dict[str, float]] = []
        self._baseline_gpu_mib = 0.0

    def start(self) -> None:
        self.samples.clear()
        self._stop.clear()
        if self.use_gpu:
            self._baseline_gpu_mib = query_gpu_metrics(self.pid)["total_vram_used_mib"]
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        prev_p, prev_s = _read_proc_cpu_ticks(self.pid)
        while not self._stop.is_set():
            time.sleep(self.interval_s)
            cur_p, cur_s = _read_proc_cpu_ticks(self.pid)
            dp = max(0, cur_p - prev_p)
            ds = max(1, cur_s - prev_s)
            prev_p, prev_s = cur_p, cur_s
            # Percentage of total system CPU (100% = all cores) and single-core equivalent
            proc_cpu_pct_of_machine = 100.0 * dp / ds
            proc_cpu_pct_cores = proc_cpu_pct_of_machine * self.ncpu
            rss = _read_proc_rss_mib(self.pid)
            gpu = query_gpu_metrics(self.pid) if self.use_gpu else {
                "proc_vram_mib": 0.0,
                "total_vram_used_mib": 0.0,
                "gpu_util_pct": 0.0,
                "gpu_power_w": 0.0,
                "gpu_temp_c": 0.0,
            }
            self.samples.append({
                "rss_mib": rss,
                "cpu_pct_machine": proc_cpu_pct_of_machine,
                "cpu_pct_cores": proc_cpu_pct_cores,
                **gpu,
            })

    def stop(self) -> dict[str, float]:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if not self.samples:
            rss = _read_proc_rss_mib(self.pid)
            gpu = query_gpu_metrics(self.pid) if self.use_gpu else {"proc_vram_mib": 0.0, "total_vram_used_mib": 0.0, "gpu_util_pct": 0.0, "gpu_power_w": 0.0, "gpu_temp_c": 0.0}
            return {
                "peak_rss_mib": round(rss, 1),
                "avg_rss_mib": round(rss, 1),
                "peak_cpu_pct_machine": 0.0,
                "avg_cpu_pct_machine": 0.0,
                "peak_cpu_pct_cores": 0.0,
                "avg_cpu_pct_cores": 0.0,
                "peak_proc_vram_mib": round(gpu["proc_vram_mib"], 1),
                "peak_gpu_delta_mib": round(max(0.0, gpu["total_vram_used_mib"] - self._baseline_gpu_mib), 1),
                "avg_gpu_util_pct": round(gpu["gpu_util_pct"], 1),
                "peak_gpu_util_pct": round(gpu["gpu_util_pct"], 1),
                "avg_gpu_power_w": round(gpu["gpu_power_w"], 1),
                "peak_gpu_power_w": round(gpu["gpu_power_w"], 1),
                "peak_gpu_temp_c": round(gpu["gpu_temp_c"], 1),
            }

        def _avg(key: str) -> float:
            return sum(s[key] for s in self.samples) / len(self.samples)

        def _max(key: str) -> float:
            return max(s[key] for s in self.samples)

        return {
            "peak_rss_mib": round(_max("rss_mib"), 1),
            "avg_rss_mib": round(_avg("rss_mib"), 1),
            "peak_cpu_pct_machine": round(_max("cpu_pct_machine"), 1),
            "avg_cpu_pct_machine": round(_avg("cpu_pct_machine"), 1),
            "peak_cpu_pct_cores": round(_max("cpu_pct_cores"), 1),
            "avg_cpu_pct_cores": round(_avg("cpu_pct_cores"), 1),
            "peak_proc_vram_mib": round(_max("proc_vram_mib"), 1),
            "peak_gpu_delta_mib": round(max(0.0, _max("total_vram_used_mib") - self._baseline_gpu_mib), 1),
            "avg_gpu_util_pct": round(_avg("gpu_util_pct"), 1),
            "peak_gpu_util_pct": round(_max("gpu_util_pct"), 1),
            "avg_gpu_power_w": round(_avg("gpu_power_w"), 1),
            "peak_gpu_power_w": round(_max("gpu_power_w"), 1),
            "peak_gpu_temp_c": round(_max("gpu_temp_c"), 1),
        }


def torch_cuda_stats() -> dict[str, float]:
    try:
        import torch
        if torch.cuda.is_available():
            return {
                "torch_vram_alloc_mib": round(torch.cuda.memory_allocated() / (1024 ** 2), 1),
                "torch_vram_max_alloc_mib": round(torch.cuda.max_memory_allocated() / (1024 ** 2), 1),
                "torch_vram_max_reserved_mib": round(torch.cuda.max_memory_reserved() / (1024 ** 2), 1),
            }
    except Exception:
        pass
    return {
        "torch_vram_alloc_mib": 0.0,
        "torch_vram_max_alloc_mib": 0.0,
        "torch_vram_max_reserved_mib": 0.0,
    }


def dir_size_mb(paths: list[Path | str]) -> float:
    seen_inodes: set[tuple[int, int]] = set()
    total = 0
    for p in paths:
        path = Path(p)
        if not path.exists():
            continue
        if path.is_file():
            st = path.stat()
            key = (st.st_dev, st.st_ino)
            if key not in seen_inodes:
                seen_inodes.add(key)
                total += st.st_size
        else:
            for root, _, files in os.walk(path):
                for fn in files:
                    fp = Path(root) / fn
                    try:
                        st = fp.stat()
                    except OSError:
                        continue
                    key = (st.st_dev, st.st_ino)
                    if key not in seen_inodes:
                        seen_inodes.add(key)
                        total += st.st_size
    return round(total / 1e6, 2)


def audio_diagnostics(wav: np.ndarray, sr: int) -> dict[str, Any]:
    w = np.asarray(wav, dtype=np.float32).reshape(-1)
    if w.size == 0:
        return {"duration_s": 0.0, "sample_rate": sr, "peak_abs": 0.0, "rms_dbfs": -99.0, "clipping_pct": 0.0, "silence_pct": 100.0}
    peak = float(np.max(np.abs(w)))
    rms = float(np.sqrt(np.mean(w ** 2)))
    rms_db = 20.0 * np.log10(max(rms, 1e-9))
    clipping = 100.0 * float(np.mean(np.abs(w) >= 0.995))
    silence = 100.0 * float(np.mean(np.abs(w) < 0.005))
    return {
        "duration_s": round(w.size / float(sr), 2),
        "sample_rate": int(sr),
        "peak_abs": round(peak, 4),
        "rms_dbfs": round(float(rms_db), 2),
        "clipping_pct": round(clipping, 3),
        "silence_pct": round(silence, 1),
    }


def concat_with_pauses(clips: list[np.ndarray], sr: int, pause_s: float = 0.30) -> np.ndarray:
    pause = np.zeros(int(sr * pause_s), dtype=np.float32)
    parts: list[np.ndarray] = []
    for i, c in enumerate(clips):
        arr = np.asarray(c, dtype=np.float32).reshape(-1)
        if arr.size == 0:
            continue
        if parts:
            parts.append(pause)
        parts.append(arr)
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(parts)


def write_wav_pcm16(path: Path | str, wav: np.ndarray, sr: int) -> None:
    import wave
    w = np.asarray(wav, dtype=np.float32).reshape(-1)
    peak = float(np.max(np.abs(w))) if w.size else 0.0
    if peak > 1.0:
        w = w / peak * 0.98
    pcm = np.rint(np.clip(w, -1.0, 1.0) * 32767.0).astype("<i2")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.tobytes())


def save_result(out_path: Path | str, payload: dict[str, Any]) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
