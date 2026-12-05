"""Bundled files and helper processes, identical in a source checkout and a frozen build."""
from pathlib import Path
import subprocess
import sys

from . import APP_ID

# A frozen build keeps its data beside its modules and points _MEIPASS there.
ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
# Windows draws small title-bar and taskbar icons from a multi-size .ico file.
ICON = ROOT / 'packaging' / ('windows' if sys.platform == 'win32' else 'linux')
ICON /= 'Folio.ico' if sys.platform == 'win32' else f'{APP_ID}.svg'
WORKER_FLAG = '--run-worker'


def worker_command(module):
    """The program and arguments that run one folio module as a separate process."""
    name = module.rpartition('.')[2]
    if getattr(sys, 'frozen', False):  # -m cannot reach inside a frozen build
        return sys.executable, [WORKER_FLAG, name]
    return sys.executable, ['-m', module]


def hidden_window():
    """subprocess flags that keep a console helper from opening a window on Windows."""
    return subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
