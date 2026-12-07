# Contributing to Folio

For a bug, describe your operating system (Linux distribution and desktop, or Windows version), Folio version, voice, and steps to reproduce. Include the expected and observed behavior. For a PDF-specific problem, a small document you can share publicly is usually enough.

Fork the repository, clone your fork, and follow the [installation guide](docs/INSTALL.md). Create a branch for one change. To run the regression suite from the project root, use the installed environment.

```bash
.venv/bin/python -m unittest discover -s tests -v
```

On Windows, use `.venv\Scripts\python -m unittest discover -s tests -v` instead.

For changes to selection, narration, or desktop integration, try the affected workflow with the included reading guide. Include those results in the pull request. Keep generated audiobooks, personal PDFs, downloaded voice weights, and virtual environments out of commits.

The reader window is in `folio/app.py`. Page coordinates and text extraction are in `folio/book.py`, and the viewer is in `folio/view.py`. Playback and export share the speech engines in `folio/voice.py`. `folio/update.py` compares the running version with the newest release and tells one build from the next. `folio/runtime.py` finds bundled files and starts helper processes the same way in a source checkout and in the built Windows program. Desktop integration lives in `packaging/linux/` and `packaging/windows/`.

Contributions to Folio's original code and documentation use the project's [AGPL-3.0-only license](LICENSE).
