"""Register Folio in the current user's applications, icons, and PDF handlers."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
APP_ID = 'io.github.rafidahad.Folio'
ASSETS = ROOT / 'packaging/linux'


def exec_argument(path):
    # The desktop entry parser unescapes backslashes before parsing Exec quoting.
    escaped = ''.join('\\' + char if char in '\\"$`' else char for char in str(path))
    return '"' + escaped.replace('\\', '\\\\').replace('%', '%%') + '"'


def register(remove=False):
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    entry = data / 'applications' / f'{APP_ID}.desktop'
    icon = data / 'icons/hicolor/scalable/apps' / f'{APP_ID}.svg'
    if remove:
        entry.unlink(missing_ok=True)
        icon.unlink(missing_ok=True)
        print('Removed Folio from the app menu.')
    else:
        entry.parent.mkdir(parents=True, exist_ok=True)
        icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ASSETS / icon.name, icon)
        template = (ASSETS / f'{entry.name}.in').read_text()
        entry.write_text(template.replace('@LAUNCHER@', exec_argument(ROOT / 'run.sh')))
        print(f'Installed {entry}')
    if entry.parent.exists() and shutil.which('update-desktop-database'):
        subprocess.run(['update-desktop-database', str(entry.parent)], check=True)
    if icon.parents[2].exists():
        os.utime(icon.parents[2], None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uninstall', action='store_true')
    register(parser.parse_args().uninstall)
