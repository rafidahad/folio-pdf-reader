# Folio

Folio is a modern offline read-aloud desktop platform for Linux and Windows, built for people who learn and absorb information best by listening. Open **PDF**, **Microsoft Word (`.docx`)**, **Markdown (`.md`)**, or **Text (`.txt`)** files, or paste any chat or article into **Paste & Listen** to hear it read aloud with synchronized sentence highlighting. Speech, English OCR, and chaptered M4B audiobook export all run locally on your device.

## Install on Linux

Use a recent x86-64 Linux desktop with a working audio output. Setup downloads the dependencies and the English narration model once. Subsequent reading works offline.

**With Flatpak (bundles Python and desktop libraries):**

```bash
flatpak install --user https://rafidahad.github.io/folio-pdf-reader/io.github.rafidahad.Folio.flatpakref
```

**With the one-line installer (no Git required):**

```bash
curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh
```

Open **Folio** from your app menu, choose **Open With → Folio** on a PDF, or run `folio` in a terminal. The [installation guide](docs/INSTALL.md) also covers Git checkouts, prerequisites, updates, and removal.

## Run on Windows

Windows 10 and 11 users can run the standalone **Folio.exe** without installing Python. Download `Folio-<version>-windows-x64.zip` from [Folio releases](https://github.com/rafidahad/folio-pdf-reader/releases), extract it, and open `Folio.exe`. Double-click **Add Folio to Start menu.cmd** in the same folder to add Folio to the Start menu and to the **Open with** menu of PDF files. Once published to Winget, you can also install it with `winget install rafidahad.Folio`. To build the program from a checkout, or to install from source instead, see the [Windows guide](docs/INSTALL-WINDOWS.md).

## Key features

- **Versatile formats:** Listen to PDFs, Word (`.docx`) files, Markdown (`.md`), plain text (`.txt`), and pasted chats or notes — with automatic headings, sentence highlighting, selection playback, and chaptered M4B audiobook export.
- **Paste & Listen studio:** Paste any conversation, article, or study note, play from your clipboard in one click, and optionally assign distinct built-in voices to different chat speakers.
- **Home dashboard & Welcome setup:** Personalized greeting with your name, quick action cards, Favorites, Recent documents, and format filters.
- **Modern Light & Dark themes + Settings:** Switch between Light, Dark, and Follow System themes (plus optional inverted night-reading PDF pages), configure default voices/models, and tune RAM usage.
- **RAM-optimized offline engine:** Lazy OCR worker, memory-bounded page cache, instant zero-reload Kokoro speaker switching, Low-RAM mode, and automatic idle voice unloading.

## Try your first listen

1. Open Folio and complete the quick **Welcome Setup** (your name, Light/Dark theme, default voice, and memory mode).
2. From **Home**, open a PDF, Word, or Markdown file — or open **Paste & Listen** and click **Paste & Play** to hear text from your clipboard right away.
3. In the Reader, drag across any passage and press **Ctrl+Enter** to play the selection, right-click a word for **Read from here**, or press **Space** to pause/resume.
4. Click **Export audio** to save a chaptered M4B audiobook at your chosen speed.

Heart and Michael speak American English. Emma and George speak British English. Compatible Piper voices can be imported from local ONNX files in **Settings**. [Hear the default Heart voice](output/audio/Heart%20preview.wav).

## Updates

When it starts, Folio asks the project's releases page, at most once a day, whether a newer version exists, and opens a window when there is one. Clear **Check for updates when Folio starts** in that window to stop. Nothing else Folio does needs a connection. Flatpak installations skip the startup network check and update through `flatpak update` or your desktop's software center. After Folio has been replaced by a newer build, it says so the next time it opens and lists what changed.

## Participate

Report a problem or suggest a feature in [GitHub Issues](https://github.com/rafidahad/folio-pdf-reader/issues). To work on the code, see [Contributing](CONTRIBUTING.md). Maintainers can follow the [release guide](docs/RELEASING.md). User-visible changes are listed in the [changelog](CHANGELOG.md).

Folio's original code and documentation are licensed under the GNU Affero General Public License, version 3 only. The model, OCR data, and fonts have their own upstream licenses. [License](LICENSE) · [Third-party notices](docs/THIRD_PARTY.md)
