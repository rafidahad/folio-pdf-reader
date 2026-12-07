"""Build a standalone Folio.exe with PyInstaller, prove that it narrates, then pack it.

Run from an installed environment after scripts/fetch_models.py:
    .venv\\Scripts\\python scripts\\build_windows.py
"""
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'packaging/windows/requirements-build.txt'
sys.path.insert(0, str(ROOT))
from folio.runtime import WORKER_FLAG, hidden_window  # noqa: E402


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def prove_narration(command):
    """The built program must export its own reading guide through the worker the reader starts."""
    with tempfile.TemporaryDirectory() as folder:
        guide = Path(command[0]).parent / '_internal/output/pdf/Reading by ear.pdf'
        args = dict(path=str(guide), password='', voice='kokoro:af_heart', speed=1.0, folder=folder)
        job = subprocess.Popen([*command, 'export'], stdin=subprocess.PIPE, text=True,
                               creationflags=hidden_window())
        try:
            job.stdin.write(json.dumps(args) + '\n')
            job.stdin.flush()  # stdin stays open: closing it is how the reader cancels an export
            code = job.wait(timeout=900)
        finally:
            if job.poll() is None:
                job.kill()
            job.stdin.close()
        if code or not (Path(folder) / 'book.m4b').is_file():
            raise SystemExit(f'The built program could not export its reading guide (exit {code}).')


def prove_https(command):
    """The built program must reach the project's releases, which it does over https."""
    result = subprocess.run([*command, 'update'], capture_output=True, text=True, timeout=120,
                            creationflags=hidden_window())
    if result.returncode or not result.stdout.startswith('v'):
        raise SystemExit('The built program cannot look up the newest release:\n'
                         + (result.stderr.strip() or result.stdout.strip()))


def add_shortcuts(folder):
    """Double-clickable ways to add or remove the Start menu entry."""
    for name, flag in (('Add Folio to Start menu.cmd', '--register'),
                       ('Remove Folio from Start menu.cmd', '--unregister')):
        (folder / name).write_bytes(f'@echo off\r\n"%~dp0Folio.exe" {flag}\r\n'.encode('ascii'))


def main():
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit(f'Install the build tools first: {sys.executable} -m pip install -r {TOOLS}')
    if platform.machine().lower() not in ('amd64', 'x86_64'):
        raise SystemExit('Build the Windows program on a 64-bit Windows installation.')
    sys.path.insert(0, str(ROOT))
    from folio import __version__

    dist = ROOT / 'dist/windows'
    folder = dist / 'Folio'
    if folder.exists():
        try:
            shutil.rmtree(folder)  # PyInstaller would do it too, but with a traceback when it cannot
        except OSError as error:
            raise SystemExit(f'Close Folio and any Explorer window showing {folder}, then build again.\n{error}')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    '--distpath', str(dist), '--workpath', str(ROOT / 'build/windows'),
                    str(ROOT / 'packaging/windows/Folio.spec')], check=True, cwd=ROOT)
    program = folder / 'Folio.exe'
    if not program.is_file():
        raise SystemExit('PyInstaller did not produce Folio.exe.')
    prove_narration([str(program), WORKER_FLAG])
    prove_https([str(program), WORKER_FLAG])
    add_shortcuts(folder)

    archive = dist / f'Folio-{__version__}-windows-x64.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as packed:
        for file in sorted(folder.rglob('*')):
            if file.is_file():
                packed.write(file, file.relative_to(dist))
    (dist / 'SHA256SUMS-windows').write_text(f'{digest(archive)}  {archive.name}\n', encoding='utf-8')
    print(f'Built and tested {archive} ({archive.stat().st_size / 2**20:.0f} MiB)')


if __name__ == '__main__':
    main()
