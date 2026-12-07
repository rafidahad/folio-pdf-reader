# Folio

Folio is a desktop PDF reader for Linux and Windows for people who want to listen while they read. Drag across a passage to hear it once, or let Folio narrate an entire book while highlighting each sentence on the original page. Speech, English OCR, and audiobook export run on your computer.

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

## Try your first book

1. Open Folio. Its two-page reading guide is ready to play.
2. Select a sentence and click **Play selection**, or press **Ctrl+Enter**.
3. Choose **Open PDF** to load your book. Under **Read aloud**, choose **Read whole PDF** to listen from page one. Right-click a word and choose **Read from here** to start at that word.
4. Press **Space** to pause or resume. Scroll ahead to browse. Turn **Follow text** on to return to the narration.
5. Choose **Export audio** to save a chaptered M4B audiobook at the selected speed. Folio uses PDF bookmarks for chapters and page boundaries when a book has no bookmarks.

Heart and Michael speak American English. Emma and George speak British English. Compatible Piper voices can be imported from local ONNX files. [Hear the default Heart voice](output/audio/Heart%20preview.wav).

Launch Folio to reopen your last PDF at its saved scroll position. Press **Space** or **Resume book** to continue continuous narration from the saved point within the sentence. If you change the voice or speed, Folio resumes at the start of that sentence. With no listening bookmark, **Space** reads from the visible text. Scanned pages use local English OCR. Reading order on complex tables and uneven columns can vary, and a manual selection can help.

## Updates

When it starts, Folio asks the project's releases page, at most once a day, whether a newer version exists, and opens a window when there is one. Clear **Check for updates when Folio starts** in that window to stop. Nothing else Folio does needs a connection. Flatpak installations skip the startup network check and update through `flatpak update` or your desktop's software center. After Folio has been replaced by a newer build, it says so the next time it opens and lists what changed.

## Participate

Report a problem or suggest a feature in [GitHub Issues](https://github.com/rafidahad/folio-pdf-reader/issues). To work on the code, see [Contributing](CONTRIBUTING.md). Maintainers can follow the [release guide](docs/RELEASING.md). User-visible changes are listed in the [changelog](CHANGELOG.md).

Folio's original code and documentation are licensed under the GNU Affero General Public License, version 3 only. The model, OCR data, and fonts have their own upstream licenses. [License](LICENSE) · [Third-party notices](docs/THIRD_PARTY.md)
