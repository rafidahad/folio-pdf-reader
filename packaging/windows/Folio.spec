# Build a standalone Folio.exe with PyInstaller, from the project root:
#   python -m PyInstaller packaging/windows/Folio.spec
# scripts/build_windows.py runs this and then packs the result.
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
from PyInstaller.utils.win32 import versioninfo

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
sys.path.insert(0, ROOT)
import _ssl  # noqa: E402
from folio import __version__  # noqa: E402

# Tool folders on PATH, Git for Windows among them, carry OpenSSL libraries under the names
# Python uses but built from other releases. Hand PyInstaller the ones beside Python's own
# _ssl module, or it may bundle those instead and the program cannot speak https.
OPENSSL = os.path.dirname(_ssl.__file__)
OPENSSL = [(os.path.join(OPENSSL, name), '.') for name in os.listdir(OPENSSL)
           if name.endswith('.dll') and name.startswith(('libssl-3', 'libcrypto-3'))]

# Files the application reaches through folio.runtime.ROOT keep their relative path.
BUNDLED = [
    ('voices', 'kokoro', 'kokoro-v1.0.onnx'),
    ('voices', 'kokoro', 'voices-v1.0.bin'),
    ('voices', 'kokoro', 'LICENSE'),
    ('voices', 'bangla', 'bangladeshi-vits.onnx'),
    ('voices', 'bangla', 'bangladeshi-vits.json'),
    ('ocr', 'eng.traineddata'),
    ('ocr', 'COPYRIGHT'),
    ('output', 'pdf', 'Reading by ear.pdf'),
    ('packaging', 'windows', 'Folio.ico'),
    ('CHANGELOG.md',),
]

# The phonemizers load a native library and language data that no import reveals.
COLLECTED = [
    collect_data_files('espeakng_loader'),
    collect_dynamic_libs('espeakng_loader'),
    collect_data_files('piper'),
    collect_data_files('kokoro_onnx'),
]


def shipped(*parts):
    source = os.path.join(ROOT, *parts)
    if not os.path.isfile(source):
        raise SystemExit(f'{source} is missing. Run scripts/fetch_models.py first.')
    return source, os.path.join(*parts[:-1]) if len(parts) > 1 else '.'


def unique(groups):
    """One entry per file: collectors and BUNDLED can reach the same one."""
    seen, entries = set(), []
    for source, dest in (entry for group in groups for entry in group):
        key = os.path.normcase(source), dest
        if key not in seen:
            seen.add(key)
            entries.append((source, dest))
    return entries


datas = unique([[shipped(*parts) for parts in BUNDLED]] + COLLECTED)

a = Analysis([os.path.join(ROOT, 'folio.pyw')], pathex=[ROOT], binaries=OPENSSL, datas=datas,
             # The frozen launcher reaches the export worker through runpy, not an import.
             hiddenimports=['folio.export'], hookspath=[], runtime_hooks=[], excludes=[],
             noarchive=False)
pyz = PYZ(a.pure)

numbers = tuple(int(part) for part in __version__.split('.')) + (0,)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Folio', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          icon=os.path.join(SPECPATH, 'Folio.ico'),
          version=versioninfo.VSVersionInfo(
              ffi=versioninfo.FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3f,
                                            flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
              kids=[
                  versioninfo.StringFileInfo([versioninfo.StringTable('040904B0', [
                      # Windows names the process and its "Open with" entry after the file description.
                      versioninfo.StringStruct('FileDescription', 'Folio'),
                      versioninfo.StringStruct('Comments', 'PDF audio reader'),
                      versioninfo.StringStruct('FileVersion', '.'.join(map(str, numbers))),
                      versioninfo.StringStruct('OriginalFilename', 'Folio.exe'),
                      versioninfo.StringStruct('ProductName', 'Folio'),
                      versioninfo.StringStruct('ProductVersion', '.'.join(map(str, numbers))),
                  ])]),
                  versioninfo.VarFileInfo([versioninfo.VarStruct('Translation', [1033, 1200])]),
              ]))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Folio')
