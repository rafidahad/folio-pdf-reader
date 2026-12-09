"""Install the verified Kokoro v1.0 and Bangladeshi VITS ONNX assets, verifying SHA-256 before replacing."""
import hashlib
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'voices/kokoro'
BANGLA_DEST = ROOT / 'voices/bangla'
BASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
BANGLA_BASE = 'https://github.com/rafidahad/folio-pdf-reader/releases/download/model-files-bangla-v1'

ASSETS = (
    (DEST, BASE, 'kokoro-v1.0.onnx', '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5'),
    (DEST, BASE, 'voices-v1.0.bin', 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d'),
    (BANGLA_DEST, BANGLA_BASE, 'bangladeshi-vits.onnx', '7e28de47dc0faa1c7bea46be7f825ac945ddf6745e7856f72fadd28b112442ea'),
)
FILES = {name: sha256 for _, _, name, sha256 in ASSETS}


def checksum(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def fetch(dest, base_url, name, digest):
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / name
    if target.is_file() and checksum(target) == digest:
        print(f'Verified {name}')
        return
    print(f'Downloading {name}…', flush=True)
    with NamedTemporaryFile(dir=dest, delete=False) as out:
        temp = Path(out.name)
    try:
        with urlopen(f'{base_url}/{name}', timeout=120) as source, temp.open('wb') as out:
            shutil.copyfileobj(source, out)
        if checksum(temp) != digest:
            raise ValueError(f'{name} failed SHA-256 verification. Run the installer again.')
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        for dest_dir, base_url, filename, sha256 in ASSETS:
            fetch(dest_dir, base_url, filename, sha256)
    except (OSError, ValueError) as error:
        raise SystemExit(f'Voice setup failed: {error}')
