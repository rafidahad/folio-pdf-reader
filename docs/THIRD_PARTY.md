# Third-party materials

Folio's original code and documentation use AGPL-3.0-only. Third-party data, fonts, libraries, and models retain their respective licenses.

| Material | Origin and notices |
| --- | --- |
| Kokoro model and voices | The installer downloads the two unmodified v1.0 assets from the ONNX runtime project's model release. Weights are distributed under Apache 2.0. [Kokoro model card and credits](https://huggingface.co/hexgrad/Kokoro-82M) · [ONNX model release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) · [license](../voices/kokoro/LICENSE) |
| Bangladeshi Bangla VITS model | Exported to ONNX (`bangladeshi-vits.onnx`) from `EMTIAZZ/bangladeshi-bangla-tts-vits`, distributed under Apache 2.0, and downloaded with SHA-256 verification during setup. [Upstream model card](https://huggingface.co/EMTIAZZ/bangladeshi-bangla-tts-vits) · [Apache 2.0 text](../voices/kokoro/LICENSE) |
| Tesseract English recognition data | The repository includes `ocr/eng.traineddata` from tessdata_fast, distributed under Apache 2.0. [Upstream project](https://github.com/tesseract-ocr/tessdata_fast) · [copyright notice](../ocr/COPYRIGHT) · [Apache 2.0 text](../voices/kokoro/LICENSE) |
| Fonts embedded in the reading guide | Lato uses the SIL Open Font License. GNU FreeFont uses the GPL with the special font exception. [Lato notice](licenses/Lato.txt) · [FreeFont notice and exception](licenses/GNU-FreeFont.txt) |
| Optional Piper models | Users can import their own local model and matching configuration. Each model has its own terms. The public source archive excludes the Lessac weights. [Lessac model card](../voices/MODEL_CARD) |
| Windows program | `scripts/build_windows.py` packs Folio and its dependencies with PyInstaller. Only its bootloader becomes part of `Folio.exe`; PyInstaller's license exception allows that in programs under any license. [PyInstaller license](https://pyinstaller.org/en/stable/license.html) |

Folio installs Python dependencies from their published distributions. These include PyMuPDF (AGPL or commercial), PySide6 (Qt for Python), Piper, kokoro-onnx, ONNX Runtime, and imageio-ffmpeg. The dependency packages carry their own notices and licenses, including those for native libraries or executables they supply. [PyMuPDF license](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) · [Qt for Python licenses](https://doc.qt.io/qtforpython-6/licenses.html)
