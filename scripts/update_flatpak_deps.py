"""Generate packaging/flatpak/python-deps.json from requirements.txt using uv.

Run whenever requirements.txt changes:
    python3 scripts/update_flatpak_deps.py
"""
import json
from pathlib import Path
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / 'requirements.txt'
OUTPUT = ROOT / 'packaging/flatpak/python-deps.json'
# Matches org.freedesktop.Platform // 25.08 (Python 3.13, glibc 2.42).
PYTHON_VERSION = '3.13'
PYTHON_PLATFORM = 'x86_64-manylinux_2_39'


def find_uv():
    uv = shutil.which('uv')
    if uv:
        return uv
    for candidate in (Path.home() / '.local/bin/uv', Path.home() / '.cargo/bin/uv'):
        if candidate.is_file():
            return str(candidate)
    raise SystemExit('uv is required to regenerate Flatpak wheel sources.')


def resolve_wheels():
    result = subprocess.run(
        [
            find_uv(), 'pip', 'compile', str(REQUIREMENTS),
            '--python-version', PYTHON_VERSION,
            '--python-platform', PYTHON_PLATFORM,
            '--format', 'pylock.toml',
            '-q',
        ],
        capture_output=True, text=True, check=True,
    )
    lock = tomllib.loads(result.stdout)
    sources = []
    for pkg in lock['packages']:
        wheels = pkg.get('wheels') or []
        if not wheels:
            raise SystemExit(f"No binary wheel resolved for {pkg['name']}=={pkg['version']}.")
        wheel = wheels[0]
        entry = {
            'type': 'file',
            'url': wheel['url'],
            'sha256': wheel['hashes']['sha256'],
        }
        if not wheel['url'].endswith('-any.whl'):
            entry['only-arches'] = ['x86_64']
        sources.append(entry)
    return sources


def build_module(sources):
    return {
        'name': 'python-deps',
        'buildsystem': 'simple',
        'build-commands': [
            'python3 -m pip install --verbose --exists-action=i --no-index '
            '--find-links="file://${PWD}" --prefix=${FLATPAK_DEST} '
            '--no-build-isolation --no-deps --ignore-installed *.whl',
        ],
        'sources': sources,
    }


def main():
    sources = resolve_wheels()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(build_module(sources), indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {OUTPUT.relative_to(ROOT)} ({len(sources)} wheels)')


if __name__ == '__main__':
    main()
