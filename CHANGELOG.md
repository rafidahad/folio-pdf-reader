# Changelog

## Unreleased

## 1.1.1

Offline Bangladeshi Bangla narration with automatic Bangla detection, automatic GPU/CPU acceleration, and selection playback bug fixes.

- **Offline Bangladeshi Bangla TTS (`Bangladeshi VITS · Bangla`):** Added a built-in 114 MB ONNX Bangladeshi Bangla voice with zero-dependency Bangla numeral, ordinal, currency, and English-term normalization (handling dates, numbers, and mixed terms like `PDF`, `Word`, and `API`), native speed control, and chaptered M4B audiobook export.
- **Automatic Bangla detection:** Opening any Bangla PDF, Word (`.docx`), Markdown (`.md`), or text document — or pasting Bangla text in **Paste & Listen** — automatically switches to **Bangladeshi VITS · Bangla**, and automatically restores your saved English voice when returning to English documents.
- **Automatic GPU acceleration with CPU fallback:** Automatically utilizes your GPU when available (CUDA on Linux/Windows, DirectML on Windows, ROCm on AMD Linux, CoreML on macOS) and falls back seamlessly to CPU on machines without a GPU, with a new **Acceleration** status row in Settings.
- **Bug fix — Paste & Listen selection popup:** Added the floating **Play selection** popup button and right-click **Play selection** menu to **Paste & Listen** in both **Edit** and **MD Preview** modes, with accurate highlight positioning for the selected text.
- **Bug fix — Markdown & Word selection playback:** Fixed Bengali Unicode typesetting, Dari (`।`/`॥`) sentence splitting, and per-line/per-character drag selection so **Play selection** and **Read from here** work smoothly across Markdown (`.md`), Word (`.docx`), and plain text (`.txt`) documents.

## 1.0.1

Major cross-platform upgrade turning Folio into a versatile offline read-aloud platform for Linux and Windows.

- Read Microsoft Word (`.docx`), Markdown (`.md`, `.markdown`), and plain text (`.txt`) documents alongside PDFs, with automatic Table of Contents, synchronized sentence highlighting, listening resume, and chaptered M4B audiobook export.
- Paste any text, notes, or chat transcript in the new **Paste & Listen** studio, with automatic live **MD Preview**, smart row-by-row Markdown table narration paired with column headers, thorough Markdown/symbol speech cleanup, full-sentence warm-amber highlighting, optional distinct Kokoro voices per chat speaker, one-click clipboard playback, and audiobook export.
- Start from a clean, distraction-free **Welcome Setup** wizard (name, theme, default voice with live voice sample preview, speed, and memory mode) and a modern **Home Dashboard** with quick actions, Favorites, Recent documents, and format filters.
- Customize **Light**, **Dark**, or **Follow System** themes (including optional inverted night-reading PDF pages), default voices/models with sample preview, startup view, and RAM behavior from the new **Settings** page.
- Lower memory usage through lazy on-demand OCR workers, memory-budgeted page caches, instant zero-reload Kokoro speaker switching, Low-RAM ONNX session mode, idle model unloading with OS memory reclamation, and a one-click **Free Cached Memory Now** control.
- Install and update Folio on Linux with one command via the self-hosted Flatpak repository or `install-linux.sh`, and run Folio natively on Windows 10 and 11 as standalone `Folio.exe` (with Winget release support).
- Read wrapped LaTeX prose as whole sentences with continuous highlighting, restore independent reading and listening positions per file, import UTF-8 Piper voices on any platform, cancel audiobook exports promptly, and receive release & post-update notices.

## 0.1.0

First public source release for Linux desktops.

- Read the original PDF with synchronized sentence highlighting, selection playback, and continuous page-by-page narration.
- Listen with four offline Kokoro English voices or import a compatible Piper model.
- Recognize scanned pages locally and export chaptered M4B audiobooks.
- Open Folio from the app menu or a PDF's **Open With** menu. The desktop entry and application icon identify the reader in the dock.
