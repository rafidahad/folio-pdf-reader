"""Install the two Kokoro v1.0 assets, verifying each file before replacing it."""
import hashlib
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

DEST = Path(__file__).resolve().parents[1] / 'voices/kokoro'
BASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
FILES = {
    'kokoro-v1.0.onnx': '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5',
    'voices-v1.0.bin': 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',
}


def checksum(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def fetch(name, digest):
    target = DEST / name
    if target.is_file() and checksum(target) == digest:
        print(f'Verified {name}')
        return
    print(f'Downloading {name}…', flush=True)
    with NamedTemporaryFile(dir=DEST, delete=False) as out:
        temp = Path(out.name)
    try:
        with urlopen(f'{BASE}/{name}', timeout=90) as source, temp.open('wb') as out:
            shutil.copyfileobj(source, out)
        if checksum(temp) != digest:
            raise ValueError(f'{name} failed SHA-256 verification. Run the installer again.')
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == '__main__':
    DEST.mkdir(parents=True, exist_ok=True)
    try:
        for filename, sha256 in FILES.items():
            fetch(filename, sha256)
    except (OSError, ValueError) as error:
        raise SystemExit(f'Voice setup failed: {error}')
