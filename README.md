# Folio

**An offline, privacy-first read-aloud platform for Linux and Windows — built for people who love to listen and learn by ear.**

[![Latest Release](https://img.shields.io/github/v/release/rafidahad/folio-pdf-reader?color=1e5642&label=Release)](https://github.com/rafidahad/folio-pdf-reader/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-285a47)](#installation)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL--3.0--only-b3502f)](LICENSE)
[![100% Offline](https://img.shields.io/badge/Runs-100%25%20Offline-1b352b)](#about-folio)

[About & Why Folio Exists](#about-folio) · [Features](#features) · [System Requirements](#system-requirements) · [Installation](#installation) · [How to Use Folio](#how-to-use-folio) · [Updates](#updates) · [Open Contribution Terms & Conditions](#open-contribution-terms--conditions)

---

## About Folio

### Why Folio was made in the first place

Reading long research papers, technical specifications, textbooks, Word drafts, Markdown notes, or long AI chat threads on a glowing screen is exhausting — and for many people, **listening is simply the best way to understand and retain information**.

Yet most read-aloud tools force an uncomfortable trade-off:
- **Cloud TTS apps** charge monthly subscriptions, throttle character limits, break offline, and require uploading your private PDFs, work drafts, and personal chats to third-party servers.
- **Built-in OS screen readers or basic robotic voices** sound mechanical, stumble over multi-column PDFs, LaTeX hyphenation, Markdown syntax (`**`, `#`, `` ` ``, `{ }`, `[ ]`), and pipe tables, and lose your place the moment you close a document.

**Folio was created to solve that cleanly:**
1. **Built for auditory learners and listeners:** Whether you learn best by listening, want to give your eyes a break, or want to turn dense study material into a portable audiobook for a walk or commute, Folio turns almost anything you read into natural neural speech.
2. **Versatile across every format you actually use:** Not just PDFs — Folio reads **Microsoft Word (`.docx`)**, **Markdown (`.md`, `.markdown`)**, **plain text (`.txt`)**, and **pasted chats or notes** with live formatting preview and smart cleanup.
3. **Private, free, and 100% offline:** Neural speech synthesis (Kokoro & Piper), English OCR for scanned pages (Tesseract via PyMuPDF), and chaptered `.m4b` audiobook encoding (FFmpeg) all run locally on your own CPU. No accounts, no API keys, no telemetry, and no cloud uploads.
4. **Respectful of your hardware:** Engineered with lazy OCR workers, instant zero-reload Kokoro speaker switching, memory-capped page caching, and automatic idle model unloading so it runs smoothly on ordinary laptops without a GPU.

---

## Features

### Multi-format Document Reader
- **Supported files:** PDF (`.pdf`, including password-protected and scanned image-only PDFs), Microsoft Word (`.docx`), Markdown (`.md`, `.markdown`), and plain text (`.txt`).
- **Synchronized sentence highlighting:** Every spoken sentence highlights in warm amber directly on the page while Folio follows along smoothly.
- **Smart PDF layout handling:** Reads two-column papers top-to-bottom, rejoins hyphenated wrapped LaTeX prose into natural spoken sentences, and recognizes scanned pages locally using offline English OCR.
- **Automatic Table of Contents:** Populates the document sidebar from PDF bookmarks, Word heading styles, or Markdown headings.
- **Independent viewing & listening memory:** Scroll ahead to browse freely while listening, then turn **Follow text** back on. Reopening a document restores both your scroll view and your exact listening bookmark partway through a sentence.

### Paste & Listen Studio (Chats, Notes, & Markdown)
- **Instant Paste & Play:** Paste any article, email, study note, or AI/messaging chat (`Ctrl+V` or **Paste & Play**) and start listening immediately.
- **Automatic MD Preview:** Pasting Markdown automatically switches to a styled, theme-matched **MD Preview** (with an **Edit / MD Preview** toggle) and highlights full sentences as they are spoken.
- **Smart Markdown Table Narration:** Pipe tables are read row by row paired naturally with their column headers — never spelling out `| --- |` pipes or divider dashes — while highlighting the active table row across all columns.
- **Smart Chat & Markdown Cleanup:** Automatically strips stars (`*`, `**`), braces/brackets (`{ }`, `[ ]`), backticks, HTML tags, raw URL prefixes, and formatting noise so speech sounds human.
- **Multi-voice Chat Playback:** Detects real multi-speaker chat transcripts (`Alice:`, `Bob:`, `[14:25] User:`, WhatsApp timestamps) and can automatically assign distinct built-in Kokoro voices to different speakers.
- **Promote or Export:** Turn any pasted text/Markdown into a paginated Reader document (**Open in Reader**) or export it directly as an `.m4b` audiobook (**Export Audio**).

### Personalized Workspace & Modern Dual Themes
- **Welcome Setup Wizard:** Distraction-free first-run setup to enter your name, preview Light/Dark themes live, audition built-in voices (*"This is my voice, and I'll be reading you the thoughts."*), and pick your memory mode.
- **Home Dashboard:** Personalized time-of-day greeting, quick action cards (**Open Document**, **Paste & Listen**, **Clipboard Quick Play**, **Reading Guide**), **Continue Listening** shortcut, **Favorites** starring, recent library with saved page progress, and format filters (**All Recent**, **Favorites**, **PDF**, **Word & MD**).
- **Light, Dark, & Follow System Themes:** Modern editorial Light theme and low-glare Midnight Dark theme, plus optional **Night Reading Pages** to softly invert bright white PDF pages in Dark mode.

### Offline Voices & Chaptered Audiobook Export
- **4 built-in neural Kokoro English voices:** **Heart** & **Michael** (American English), **Emma** & **George** (British English). [Listen to the default Heart voice sample](output/audio/Heart%20preview.wav).
- **Built-in offline Bangladeshi Bangla voice (`Bangladeshi VITS · Bangla`):** 114 MB native ONNX model with built-in Bangla numeral, currency, and English-term normalization, Dari (`।`/`॥`) sentence splitting, and automatic Bangla detection across PDF, Word, Markdown, plain text, and Paste & Listen.
- **Automatic GPU acceleration with CPU fallback:** Automatically utilizes your GPU (CUDA on Linux/Windows, DirectML on Windows, ROCm/CoreML) when available and falls back seamlessly to CPU on machines without a GPU.
- **Custom Piper voices:** Import any compatible local Piper `.onnx` model (with its matching `.onnx.json` config) directly from **Settings**.
- **Chaptered M4B Audiobook Export:** Export any PDF, Word, Markdown, text file, or pasted note as a chaptered `.m4b` audiobook at your selected voice and speed (`0.75×` to `2×`), with prompt cancel support.

### RAM-Optimized Architecture
- **Lazy OCR worker:** No OCR background process is spawned until an image-only PDF page actually needs recognition, and the worker shuts down automatically 30 seconds after scans finish.
- **Zero-reload Kokoro speaker switching:** Switching among Heart, Michael, Emma, and George reuses the loaded ONNX session instantaneously with zero extra RAM.
- **Balanced & Low RAM modes:** Memory-budgeted page pixmap cache (96 MiB / 5 pages in Balanced; 48 MiB / 3 pages + CPU arena off + 2 threads in Low RAM), MuPDF store shrinking when switching views, automatic idle narrator unloading with OS memory reclamation (`malloc_trim` on Linux / working-set trim on Windows), and a manual **Free Cached Memory Now** control in **Settings**.

---

## System Requirements

Folio runs **100% on CPU** — no dedicated GPU is required.

| Requirement | Minimum | Recommended |
| --- | --- | --- |
| **Operating System** | 64-bit (`x86_64`) desktop Linux (X11 or Wayland) or Windows 10 / 11 (64-bit `x64`) | Recent Ubuntu, Fedora, Mint, Arch, or Windows 11 (64-bit) |
| **Processor (CPU)** | Dual-core 64-bit x86-64 CPU | Quad-core x86-64 CPU (for fast synthesis, OCR, and M4B export) |
| **Memory (RAM)** | 4 GB *(use **Low RAM** mode in Settings)* | 8 GB+ |
| **GPU** | None required (CPU fallback built in) | Optional NVIDIA CUDA / Windows DirectML GPU (automatically used when available) |
| **Disk Space** | ~1 GB (Windows standalone) / ~1.5 GB (Linux Flatpak) / ~3 GB free during source `.venv` setup | 3+ GB free (plus space for exported `.m4b` audiobooks) |
| **Audio** | Any working speakers or headphones | — |
| **Internet** | Needed once for installation & updates | Fully offline afterward |

---

## Installation

### Linux — Option 1: Flatpak *(Recommended — one command, bundles Python & system libraries)*

Works across Ubuntu, Fedora, Linux Mint, Arch, Pop!_OS, SteamOS, and any distro with [Flatpak](https://flatpak.org/setup/):

```bash
flatpak install --user https://rafidahad.github.io/folio-pdf-reader/io.github.rafidahad.Folio.flatpakref
```

- Automatically downloads and SHA-256 verifies the Kokoro voice assets during installation.
- Runs completely offline after setup (no runtime network permission).
- **Update:** `flatpak update` (or via GNOME Software / KDE Discover).
- **Uninstall:** `flatpak uninstall --user io.github.rafidahad.Folio`.

### Linux — Option 2: One-Line Installer *(no Git or Flatpak required)*

```bash
curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh
```

- Verifies `SHA256SUMS`, installs into `~/.local/opt/folio`, provisions Python 3.11 via **uv** automatically if needed, adds **Folio** to your app menu and **Open With**, and creates `~/.local/bin/folio`.
- **Update:** Re-run the same command (existing verified voice files are preserved automatically).
- **Uninstall:** `curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh -s -- --uninstall`.

### Linux — Option 3: From Git *(for contributors & developers)*

```bash
mkdir -p ~/.local/opt
git clone https://github.com/rafidahad/folio-pdf-reader.git ~/.local/opt/folio-pdf-reader
cd ~/.local/opt/folio-pdf-reader
./install.sh
```

See the full [Linux Installation Guide](docs/INSTALL.md) for system library prerequisites, offline tarball verification, and troubleshooting.

### Windows 10 & 11 — Standalone Program *(no Python required)*

1. Download `Folio-<version>-windows-x64.zip` and `SHA256SUMS-windows` from [Folio Releases](https://github.com/rafidahad/folio-pdf-reader/releases).
2. Extract the archive and open **`Folio.exe`** inside the `Folio` folder (~1 GB extracted; everything including Kokoro voices is bundled).
3. Optional: Double-click **`Add Folio to Start menu.cmd`** to add Folio to the Start menu and the **Open with** menu for `.pdf`, `.docx`, `.md`, and `.txt` files.

See the [Windows Installation Guide](docs/INSTALL-WINDOWS.md) for checksum verification, Winget instructions, building `Folio.exe` from source, and uninstalling.

---

## How to Use Folio

### 1. Complete the Welcome Setup
On first launch, Folio opens a clean setup card:
1. Enter **Your name** (used for your personalized Home greeting).
2. Choose **Appearance** (**Light**, **Dark**, or **Follow System**) with instant live preview.
3. Pick your **Default voice** and click **▶ Preview** to audition it live (*"This is my voice, and I'll be reading you the thoughts."*).
4. Set your **Default speed** and **Memory mode** (**Balanced** or **Low RAM**), then click **Start Listening**.

### 2. Navigate from the Home Dashboard
- **Open Document:** Pick any `.pdf`, `.docx`, `.md`, `.markdown`, or `.txt` file — or drag and drop a file directly onto the Folio window.
- **Paste & Listen:** Jump straight into the Paste & Listen studio to paste text, Markdown, or chat logs.
- **Clipboard Quick Play:** Pastes whatever is currently on your clipboard and begins reading immediately.
- **Your Library:** Reopen recent documents at your exact saved scroll and listening position, filter by **Favorites**, **PDF**, or **Word & MD**, or star items you return to often.

### 3. Read & Listen in the Reader
- **Drag across any passage** and click **Play selection** (or press `Ctrl+Enter`) to hear just that selection.
- **Right-click any word** and choose **Read from here** to start continuous narration from that exact point.
- Use **Read aloud ▾** on the bottom bar to start from page 1, read from the current page, play a selection, or stop.
- Press **`Space`** to pause/resume. Scroll ahead freely to skim; toggle **Follow text** back on to jump back to the active highlight.
- Click **Export audio** to save the entire document as a chaptered `.m4b` audiobook.

### 4. Paste Chats, Articles, & Markdown in Paste & Listen
- Paste any content (`Ctrl+V` or **Paste & Play**). Markdown content automatically switches into formatted **MD Preview**; switch between **Edit** and **MD Preview** anytime.
- Leave **Smart chat & Markdown cleanup** enabled to strip formatting symbols and read Markdown tables row-by-row paired with column headers.
- Enable **Distinct voices per chat speaker** to hear multi-person chat transcripts with alternating Kokoro voices.
- Select any phrase in **Edit** or **MD Preview** and press `Ctrl+Enter` (or **Read aloud → Play selection**) to hear just that part, or click **Export Audio** to save it as an `.m4b` file.

### 5. Customize in Settings
Open **Settings** from the top bar to change your display name, switch themes or toggle **Night reading** inverted PDF pages, import or remove custom Piper `.onnx` voices, choose whether Folio opens to **Home** or your last document, configure idle voice unloading, or click **Free Cached Memory Now** to immediately reclaim RAM.

### Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+O` | Open a PDF, Word, Markdown, or Text document |
| `Space` *(in Reader)* | Play / pause narration (resumes saved listening position or visible text) |
| `Ctrl+Enter` | Play selected passage (or play pasted text in Paste & Listen) |
| `Esc` | Stop playback |
| `Ctrl+Scroll` *(in Reader)* | Zoom document in or out |
| `Ctrl+V` *(in Paste & Listen)* | Paste text or Markdown (works in both Edit and MD Preview) |

---

## Updates

- **Linux Flatpak:** Updates automatically through `flatpak update` or your desktop's Software Center (the startup GitHub network check is disabled inside Flatpak).
- **Linux script / Git & Windows:** On startup (at most once per day), Folio checks the project's GitHub Releases page for a newer version and offers a prompt when an update is available. Uncheck **Check for updates when Folio starts** in that window (or in **Settings**) to disable checks completely.
- After upgrading to a newer version, Folio displays a one-time *"Folio was updated"* summary listing what changed.

---

## Open Contribution Terms & Conditions

Folio is open-source software and warmly welcomes community contributions — including bug reports, feature improvements, UI polish, documentation, packaging fixes, and new format or accessibility ideas.

By submitting a pull request, patch, issue attachment, documentation edit, or other contribution to this repository, you agree to the following terms and conditions:

1. **License Agreement (Inbound = Outbound — AGPL-3.0-only):**
   - All original code and documentation you contribute to Folio are licensed under the **GNU Affero General Public License, version 3 only (`AGPL-3.0-only`)**, matching [LICENSE](LICENSE).
   - You confirm that you are the original author of the contribution (or have full legal permission to submit it under `AGPL-3.0-only`) and that it does not infringe any third-party copyright, patent, or confidentiality obligation.
2. **Offline-First & Privacy Commitment:**
   - Core reading, narration, OCR, and audiobook export features must remain **100% offline, local, and free of telemetry, ads, account walls, or mandatory cloud APIs**.
   - Any optional network feature (such as release checks) must be clearly documented, privacy-respecting, and easy for users to disable.
3. **Zero Proprietary or Bloat Assets in Git:**
   - Do not commit proprietary binaries, personal PDFs/documents, generated `.m4b` audiobooks, virtual environments (`.venv`), or large model weights (`*.onnx`, `*.bin`) into Git history.
   - Any third-party dependency, font, or asset added must carry a license compatible with `AGPL-3.0-only` and be documented in [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
4. **Cross-Platform Quality & Testing:**
   - Keep pull requests focused on one logical change with clear commit messages.
   - Add or update regression tests under `tests/` and verify the full test suite passes (`python -m unittest discover -s tests -v`) on Linux and/or Windows before submitting.
   - Respect cross-platform paths and runtime helpers in `folio/runtime.py` so source checkouts, Flatpak sandboxes, and frozen `Folio.exe` builds continue to work identically.
5. **Respectful Collaboration & Maintainer Discretion:**
   - Treat all contributors and users with respect, constructive feedback, and patience.
   - Maintainers review contributions in good faith and reserve the right to request changes, decline pull requests that fall outside Folio's scope or quality bar, or close abusive/spam submissions.
6. **Warranty Disclaimer:**
   - Contributions are provided *"as is"* without warranty of any kind, consistent with the terms of the GNU Affero General Public License v3.

For development setup, codebase layout, and PR submission steps, read [CONTRIBUTING.md](CONTRIBUTING.md). Maintainers can follow the [Release Guide](docs/RELEASING.md). User-visible changes are tracked in [CHANGELOG.md](CHANGELOG.md).

---

## License & Third-Party Notices

Folio's original source code and documentation are licensed under the **GNU Affero General Public License, version 3 only (`AGPL-3.0-only`)**. Voice models, OCR data, fonts, and upstream libraries retain their respective open-source licenses.

[License (AGPL-3.0-only)](LICENSE) · [Third-Party Notices](docs/THIRD_PARTY.md) · [Changelog](CHANGELOG.md) · [Report an Issue](https://github.com/rafidahad/folio-pdf-reader/issues)
