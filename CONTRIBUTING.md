# Contributing to Folio

Thank you for your interest in improving Folio! Contributions of every size — bug reports, feature patches, documentation improvements, tests, and packaging updates — are welcome.

## Reporting a Bug or Requesting a Feature

Open an issue on [GitHub Issues](https://github.com/rafidahad/folio-pdf-reader/issues).

For bug reports, please include:
- Operating system (Linux distribution + desktop environment, or Windows 10/11 version)
- Installation method (Flatpak, `install-linux.sh`, Git checkout, or Windows `Folio.exe`)
- Folio version, active voice, and theme
- Clear steps to reproduce, expected behavior, and observed behavior
- For document-specific issues (PDF, `.docx`, or `.md`), a small public sample file if possible

## Development Setup

Fork the repository, clone your fork, and follow the [Linux installation guide](docs/INSTALL.md) or [Windows installation guide](docs/INSTALL-WINDOWS.md). Create a focused branch for one change.

Run the full regression test suite from the project root:

```bash
# Linux
.venv/bin/python -m unittest discover -s tests -v

# Windows
.venv\Scripts\python -m unittest discover -s tests -v
```

Validate Linux desktop and Flatpak metadata if you edit files under `packaging/`:

```bash
appstreamcli validate --pedantic packaging/flatpak/io.github.rafidahad.Folio.metainfo.xml
sed 's|@LAUNCHER@|folio|g' packaging/linux/io.github.rafidahad.Folio.desktop.in > /tmp/folio.desktop
desktop-file-validate /tmp/folio.desktop
rm -f /tmp/folio.desktop
```

If you change `requirements.txt`, regenerate the pinned offline Flatpak wheel manifest:

```bash
python3 scripts/update_flatpak_deps.py
```

For changes to selection, narration, Paste & Listen, themes, or desktop integration, manually verify the affected workflow and summarize your test results in the pull request.

## Codebase Map

| Module / Path | Responsibility |
| --- | --- |
| `folio/app.py` | Main window (`Reader`), navigation, library state, OCR worker lifecycle, export wiring |
| `folio/screens.py` | Welcome onboarding, Home dashboard, Paste & Listen studio (Edit + MD Preview), Settings |
| `folio/documents.py` | Word (`.docx`), Markdown (`.md`), plain text (`.txt`), smart tables, and chat/speech cleanup |
| `folio/book.py` | Document abstraction (`Book`), PDF text extraction, reading order, sentence chunking, OCR |
| `folio/view.py` | Paginated document canvas (`Pages`), memory-capped pixmap cache, selection & highlights |
| `folio/player.py` | Audio playback queue, lookahead buffering, multi-voice segments, idle model unloading |
| `folio/voice.py` | Offline Kokoro and Piper ONNX narration engines and zero-reload Kokoro speaker switching |
| `folio/export.py` | Isolated chaptered `.m4b` audiobook export worker |
| `folio/style.py` | Light & Dark theme palettes, QSS stylesheet, vector icons, and combobox delegates |
| `folio/runtime.py` | Frozen/Flatpak/checkout asset paths, helper process invocation, OS memory reclamation |
| `folio/update.py` | Daily release-tag comparison and post-update changelog notice |
| `folio/register.py` | Windows Start menu and Open With file association registration |
| `packaging/` | Linux `.desktop` + SVG icon, self-hosted Flatpak manifest + metainfo, Windows PyInstaller spec |
| `scripts/` | `install-linux.sh`, `desktop.py`, `fetch_models.py`, `package-release.sh`, `build_windows.py`, `winget_manifests.py`, `update_flatpak_deps.py` |

## Open Contribution Terms & Conditions

By submitting a pull request, patch, issue attachment, or documentation change to this repository, you agree to the following terms:

1. **License Grant (AGPL-3.0-only):** All original code and documentation contributed to Folio are licensed under the GNU Affero General Public License, version 3 only ([LICENSE](LICENSE)). You certify that you authored the contribution or have the legal right to submit it under `AGPL-3.0-only`.
2. **Offline-First & Privacy Standard:** Folio must keep reading, narration, OCR, and audiobook export 100% local and offline, with no telemetry, tracking, ads, or mandatory cloud dependencies.
3. **Clean Repository & Third-Party Compliance:** Keep personal PDFs, generated `.m4b` files, downloaded voice weights (`*.onnx`, `*.bin`), and virtual environments out of commits. Any new third-party library or asset must be `AGPL-3.0-only`-compatible and documented in [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
4. **Testing & Cross-Platform Compatibility:** Include tests for new behavior or bug fixes, keep the regression suite green on both Linux and Windows, and route bundled paths and subprocess calls through `folio/runtime.py`.
5. **Conduct & Review:** Communicate respectfully and constructively. Maintainers may request revisions or decline pull requests that conflict with Folio's architecture, offline-first mission, or maintainability standards.
6. **As-Is Basis:** Contributions are provided without warranty of any kind, in accordance with `AGPL-3.0-only`.
