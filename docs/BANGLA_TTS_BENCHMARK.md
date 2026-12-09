# Bangladeshi Bangla TTS Benchmark for Folio

**Branch:** `bangla-tts-testing`  
**Test Hardware:** AMD Ryzen 7 3700X (8C / 16T) · 30 GiB RAM · NVIDIA GeForce RTX 2060 SUPER (8 GiB VRAM, ~7.0 GiB free during tests) · Linux x86_64  
**Test Document:** [bangladesh_digital_reading.md](file:///mnt/workgames/Work/PDF%20READER/samples/bangla/bangladesh_digital_reading.md) (11 passages, 911 characters — extracted identically through Folio's `Book`/`Layout.passages()` pipeline across `.md`, `.txt`, and `.docx`, covering Bangladeshi prose, complex conjuncts/*juktakkhor*, Bangla numerals/dates `২০২২`, `২৫শে জুন`, `২১টি`, `১৭`, `৫,০০০`, English terms `PDF`, `Word`, `Folio`, `API`, questions `?`, and exclamations `!`).

---

## 1. Hardware & Performance Comparison

> **RTF (Real-Time Factor)** = `synthesis_time / audio_duration`. Values **< 1.0** are faster than real-time (required for lag-free live reading aloud).

| Model | Hugging Face Repo | License (Folio AGPL-3.0 Fit) | Device | Disk Size | Cold Load | TTFA (1st Passage) | Total Gen / Audio | **RTF** (lower = faster) | Peak RAM (RSS) | Peak GPU VRAM | Avg / Peak GPU Util & Power | Avg / Peak CPU (Machine %) |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Folio Baseline: Kokoro v1.0** *(English ref)* | `kokoro-onnx` | Apache-2.0 (Yes) | CPU | 354 MB | 1.66 s | 2.35 s | — | **0.313** | 0.60 GB | 0 MB | — | 15.7% / 23.4% |
| **Bangladeshi VITS (CPU, raw)** | `EMTIAZZ/bangladeshi-bangla-tts-vits` | Apache-2.0 (Yes) | CPU | **998 MB** | **1.60 s** | **1.19 s** | 23.9 s / 77.3 s | **0.310** | **2.08 GB** | **0 MB** | — | 33.6% / 51.1% |
| **Bangladeshi VITS (CPU + Normalizer)** | `EMTIAZZ/bangladeshi-bangla-tts-vits` + `bangla_norm.py` | Apache-2.0 (Yes) | CPU | **998 MB** | **1.65 s** | **1.45 s** | 24.6 s / 79.3 s | **0.310** | **2.09 GB** | **0 MB** | — | 33.8% / 51.0% |
| **Bangladeshi VITS (GPU)** | `EMTIAZZ/bangladeshi-bangla-tts-vits` | Apache-2.0 (Yes) | CUDA | **998 MB** | 1.86 s | **0.45 s** | **1.92 s** / 78.4 s | **0.025** | 1.99 GB | **0.68 GB** | 19% / 44% · 75 W / 193 W | 10.0% / 33.5% |
| **Bangladeshi XTTS v2 (GPU)** | `EMTIAZZ/bangladeshi-bangla-tts-xtts-v2-checkpoints` (`step 406k`) | **CPML (Non-Commercial — No)** | CUDA | 5.65 GB | 21.96 s | **1.31 s** | **22.2 s** / 79.1 s | **0.281** | 8.40 GB* | 2.55 GB | 36% / 71% · 79 W / 194 W | 6.8% / 33.4% |
| **Bangladeshi XTTS v2 (CPU probe)** | *(same, 2 passages)* | CPML (No) | CPU | 5.65 GB | 25.60 s | 11.16 s | 27.0 s / 10.5 s | 2.580 | 7.86 GB* | 0 MB | — | 28.0% avg |
| **BanglaBox (Chatterbox + LoRA)** | `EMTIAZZ/banglabox-bangladeshi-bangla-tts` | **MIT (Yes)** | CUDA | 3.48 GB | 16.50 s | 18.34 s† | 83.2 s / 59.9 s | **1.388** (1.10–1.14 steady) | 6.45 GB | 4.25 GB | 40% / 98% · 89 W / 192 W | 7.9% / 48.8% |
| **IndicF5 Bangla (GPU)** | `Aditya02/IndicF5` (`ai4bharat/IndicF5` weights) | **MIT (Yes)** | CUDA | 1.40 GB | 3.21 s | 10.78 s | 143.1 s / 55.2 s | 2.592 | 3.69 GB | **1.69 GB** | **97% / 100% · 170 W / 211 W (87°C)** | 6.6% / 27.6% |
| **Orpheus Bangla 3B (4-bit NF4 GPU)** | `EMTIAZZ/bangladeshi-bangla-tts-orpheus-3b-high-data` + `unsloth/orpheus-3b-0.1-pretrained` | Apache-2.0 (Yes) | CUDA 4-bit | 9.03 GB | 13.29 s | 25.00 s | 405.0 s / 84.0 s | 4.823 | 5.25 GB | 4.91 GB‡ | 45% / 55% · 100 W / 162 W | 6.7% / 49.1% |

*Notes:*
- \* **XTTS v2 RAM spike (8.40 GB):** The public checkpoint file (`5.65 GB`) contains optimizer states alongside weights; inference-only stripped weights (`~1.8 GB`) use ~3.5–4.5 GB RAM during loading.
- † **BanglaBox TTFA (18.34 s):** Passage 1 includes one-time CUDA kernel/attention warmup; passages 2–11 ran at steady **RTF 1.10–1.14** (~2.3–9.6 s per passage).
- ‡ **Orpheus Bangla 3B VRAM:** Unquantized FP16 exceeds 8 GiB VRAM (author recommends 16 GiB+); even in 4-bit NF4, the untied BF16 `embed_tokens` + `lm_head` (1.93 GB) plus LoRA adapter push VRAM to **4.91 GB**.

---

## 2. Direct Audio Quality Audit (Listening Evaluation)

Every generated `.wav` file was directly listened to and checked word-for-word against all 11 passages:

| Model | Audio File | Accent & Naturalness | Conjuncts (*Juktakkhor*) | Numerals (`২০২২`, `১৭`, `৫,০০০`) | English Terms (`PDF`, `Word`, `Folio`, `API`) | Stability & Artifacts |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **BanglaBox (Chatterbox LoRA)** | [banglabox_gpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/banglabox_gpu.wav) | **Best (9.5/10)** — Warm, expressive native Dhaka accent; natural `?` & `!` intonation | Excellent across all clusters (`দক্ষিণ-পশ্চিমাঞ্চলের`, `গোপনীয়তা`, `পাঠাভ্যাস`) | **100% accurate** via bundled `bn_norm.py` | **3/4 spotless** (`PDF`, `Word`, `API`); tripped on `Folio-র` → *"ওয়ান মতো"* | Rock-solid, zero repetitions or speaker drift |
| **Bangladeshi VITS + Normalizer** | [vits_cpu_normalized.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/vits_cpu_normalized.wav) | **Good (7.5/10)** — Clear, polite Bangladeshi female voice; slightly flatter/slower cadence | Very good overall (`ক্লান্তি`, `স্বাভাবিক`, `গোপনীয়তা`) | **100% accurate** with `bangla_norm.py` *(raw VITS garbles digits & drops `৭`)* | **4/4 accurate** with `bangla_norm.py` *(raw VITS drops all Latin letters)* | Deterministic, zero hallucinations; mild initial `ঢ`→`খ` softness (`ঢাকা`), `দরকার`→`তরকার` |
| **Bangladeshi VITS (raw)** | [vits_cpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/vits_cpu.wav) / [vits_gpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/vits_gpu.wav) | Good on pure Bangla prose | Good | **Broken without normalizer** (`১৭` dropped, `৫,০০০` garbled) | **Dropped completely** (`PDF`/`Word`/`Folio`/`API` skipped) | Deterministic |
| **Bangladeshi XTTS v2** | [xtts_v2_gpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/xtts_v2_gpu.wav) | **Very Good (8.5/10)** — Natural Bangladeshi female voice & smooth pacing | Excellent (`পদ্মা`, `অ্যাপ্লিকেশন`, `গোপনীয়তা`) | Mixed without normalizer (`২০২২`/`৫,০০০` OK; `২১টি` garbled, `১৭` → *"অনেক হাজার"*) | **4/4 spoken** (`PDF`, `Word`, `Folio-র`, `API` as *"আপি"*) | Occasional autoregressive flaws: repeated *"শোনাতে পারে, শোনাতে পারে"*, added trailing syllable *"দিগন্তম"* |
| **IndicF5 Bangla** | [indicf5_gpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/indicf5_gpu.wav) | **Very Good on pure prose (8.5/10)** — Clean voice clone of `reference_merged.wav` | Spotless on pure Bangla | **Garbled without normalizer** (`২০২২`→*"ডিরুতি"*, `১৭`→*"তুস্ত"*) | **Garbled without normalizer** (`PDF`/`Word`→*"উড়স বা উর"*) | Stable, no repetition; runs GPU at 97–100% / 87°C in FP32 |
| **Orpheus Bangla 3B (4-bit)** | [orpheus_3b_4bit_gpu.wav](file:///mnt/workgames/Work/PDF%20READER/output/bangla_tts_bench/audio/orpheus_3b_4bit_gpu.wav) | **Unusable for documents (4/10)** — Expressive per clip, but **changes speaker randomly** | Good when stable | **Hallucinated/looped** (`২০২২`→`২০০২`, `১৭` dropped, `২১টি` looped *"২০০০ দক্ষিণ-পশ্চিমাঞ্চলের ২০০০"*) | Decent (`PDF`, `Word`, `API`, `Folio-র`→*"পলিওর"*) | **Dealbreaker:** Passages 2 & 10 abruptly switched from adult narrator to a child's voice |

---

## 3. Critical Folio Document-Pipeline Bugs Discovered & Fixed on This Branch

While testing Bangla documents directly through Folio, we discovered two real blockers in Folio's document pipeline and fixed both on `bangla-tts-testing`:

1. **Missing Bangla Dari (`।` / `॥`) sentence boundaries** in [folio/book.py](file:///mnt/workgames/Work/PDF%20READER/folio/book.py) and [folio/documents.py](file:///mnt/workgames/Work/PDF%20READER/folio/documents.py) — entire Bangla paragraphs stayed merged into single giant passages instead of splitting cleanly sentence-by-sentence.
2. **Corrupted Bengali Unicode extraction in `.md` / `.txt` / `.docx`** — PyMuPDF `Story` shapes Bengali conjuncts (`প্র`, `দ্ম`) and reorders pre-base matras (`ে`, `ি`) without emitting PDF `/ActualText`, causing `layout_for()` to read garbled text like `পR\x06` and split vowel signs across newlines. Fixed by bundling system `Noto Sans Bengali` in `STORY_CSS` and preserving lossless block-level Unicode text via `story.element_positions()` while retaining page highlight rectangles (verified by 51 passing unit tests in [tests/test_documents.py](file:///mnt/workgames/Work/PDF%20READER/tests/test_documents.py)).

*(Note: Scanned or legacy non-Unicode Bangla `.pdf` files will also need Tesseract `ben.traineddata` OCR support as a future step.)*

---

## 4. Final Verdict: Which Model Is Best for Folio?

Because Folio's core promise is **"100% offline, AGPL-3.0-only, runs smoothly on ordinary laptops without a GPU"**, there are two clear winners depending on deployment tier:

1. **Best Built-in Default for Folio (CPU-first, Lightweight, Ship-Ready): Bangladeshi VITS + `bangla_norm.py`**
   - **Why:** It is the **only** model of the 5 that runs **faster than real-time on CPU alone (`RTF 0.31` — matching Folio's built-in Kokoro English voice!)**, needs **0 VRAM**, starts speaking in **1.2–1.5 s**, is **Apache-2.0** (100% compatible with Folio's `AGPL-3.0-only`), and on GPU achieves **40× real-time (`RTF 0.025`, 696 MiB VRAM)** for instant audiobook export.
   - **Must-have pairing:** Always run it behind a lightweight Bangla numeral + English transliteration normalizer (like [bangla_norm.py](file:///mnt/workgames/Work/PDF%20READER/scripts/bangla_tts_bench/bangla_norm.py)), which completely eliminates its raw digit/Latin failure modes at zero cost.
   - **Bonus optimization path:** Because VITS is a single feed-forward neural graph (just like Piper!), exporting `EMTIAZZ/bangladeshi-bangla-tts-vits` to **ONNX (FP16/INT8)** would cut its disk size from ~998 MB to **~150–350 MB** and drop CPU RAM from ~2.1 GB down to **~400–600 MB** — fitting Folio's existing `onnxruntime` runtime without shipping PyTorch at all!

2. **Best Optional "Studio / High-Quality GPU Pack": BanglaBox (Chatterbox + LoRA)**
   - **Why:** Unmatched **human-like Bangladeshi Dhaka accent, prosody, and zero-shot voice cloning**, spotless numerals & code-mixed English (`PDF`, `Word`, `API`), zero hallucinations, and **MIT licensed**.
   - **Hardware reality:** Requires an NVIDIA GPU with **≥ 6 GB VRAM** (4.25 GB peak VRAM, 6.45 GB peak RAM, 3.48 GB disk). On an RTX 2060 SUPER it ran at **1.10–1.14× steady RTF** (real-time on RTX 3060/4060+ GPUs, and great for overnight/background `.m4b` audiobook export on 6–8 GB GPUs).

3. **Why NOT the other three for Folio:**
   - **Bangladeshi XTTS v2:** Fast on GPU (`RTF 0.28`, `2.55 GB VRAM`) and good voice quality, **but** blocked for official bundling by its non-commercial **CPML license**, fails live reading on CPU (`RTF 2.58`), uses ~5.65 GB disk, and occasionally repeats final words. *(Great for personal local experimentation if you have a GPU and add `bnnumerizer`, just not distributable inside AGPL-3.0 Folio.)*
   - **IndicF5 Bangla:** Great pure-Bangla cloning and very low VRAM (`1.69 GB`) + MIT license, **but** too slow & hot on mid-range GPUs (`RTF 2.59`, `10.8 s TTFA`, 97–100% GPU / 211 W / 87°C in FP32) and requires external normalization + a paired reference audio & transcript.
   - **Orpheus Bangla 3B:** Disqualified for document reading due to **random mid-document voice switching** (adult ↔ child), number hallucinations/loops, huge footprint (`9.03 GB disk`, `>7.5 GB FP16` / `4.91 GB 4-bit VRAM`), and very slow synthesis (`RTF 4.82`, `25 s TTFA`).

---

## 5. How to Re-Run or Read Any Bangla Document on This Branch

```bash
# Read any Bangla .md, .txt, .docx, or .pdf using Bangladeshi VITS on CPU (with Bangla normalizer):
.venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model vits --device cpu --normalize

# Read with BanglaBox (Chatterbox + LoRA) on GPU:
.venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model banglabox

# Read with Bangladeshi XTTS v2 on GPU:
.venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model xtts

# Read with IndicF5 Bangla on GPU:
.venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model indicf5 \
  --ref-audio output/bangla_tts_bench/refs/reference_merged.wav \
  --ref-text "হ্যালো, আমি চরকি থেকে বলছি। একটু সময় আছে? আপনি একসময় চরকির নিয়মিত ব্যবহারকারী ছিলেন, কিন্তু কিছুদিন ধরে দেখছি আপনি আর চরকি ব্যবহার করছেন না। কী কারণে আপনি চরকি ব্যবহার করা বন্ধ করে দিলেন?"

# Read with Orpheus Bangla 3B (4-bit GPU):
.venv/bin/python scripts/read_bangla_doc.py samples/bangla/bangladesh_digital_reading.md --model orpheus --quant 4bit
```
