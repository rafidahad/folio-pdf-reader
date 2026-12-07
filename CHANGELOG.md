# Changelog

## Unreleased

- Install and update Folio on Linux with one command, either through the self-hosted Flatpak repository or the standalone `install-linux.sh` release script.

- Keep the narration speed dropdown readable on dark Linux desktop themes.

- Run Folio on Windows 10 and 11, as the standalone program `Folio.exe` or from a source checkout. Setup adds Folio to the Start menu and to the **Open with** menu of PDF files.

- Import Piper voices on systems whose default text encoding is not UTF-8.

- Cancel an audiobook export promptly on every platform, and keep its encoder from opening a console window on Windows.

- Keep dialogs readable when the desktop uses a dark color scheme.

- Read every name in the narration voice and speed menus. Their rows were painted in the menu box's own colors, which left the voice names light on a light background and gave the current speed no visible highlight.

- Offer a newer release when one is published, asking the project's releases page at most once a day. After Folio has been replaced by a newer build, say so the next time it opens and list what changed.

- Read wrapped LaTeX prose as whole sentences, including words hyphenated across printed lines. Sentence highlighting follows the text across those lines.

- Reopen the last PDF at its saved scroll position and resume book narration partway through a sentence. Viewing and listening positions are remembered independently for each PDF.

## 0.1.0

First public source release for Linux desktops.

- Read the original PDF with synchronized sentence highlighting, selection playback, and continuous page-by-page narration.
- Listen with four offline Kokoro English voices or import a compatible Piper model.
- Recognize scanned pages locally and export chaptered M4B audiobooks.
- Open Folio from the app menu or a PDF's **Open With** menu. The desktop entry and application icon identify the reader in the dock.
