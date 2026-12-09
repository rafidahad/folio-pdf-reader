"""Bundled files and helper processes, identical in a source checkout and a frozen build."""
import ctypes
import gc
import os
from pathlib import Path
import subprocess
import sys

from . import APP_ID

# A frozen build keeps its data beside its modules and points _MEIPASS there.
ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
FLATPAK_INFO = Path('/.flatpak-info')
FLATPAK_EXTRA = Path('/app/extra')
# Windows draws small title-bar and taskbar icons from a multi-size .ico file.
ICON = ROOT / 'packaging' / ('windows' if sys.platform == 'win32' else 'linux')
ICON /= 'Folio.ico' if sys.platform == 'win32' else f'{APP_ID}.svg'
WORKER_FLAG = '--run-worker'


def in_flatpak():
    """Whether Folio is running inside a Flatpak sandbox."""
    return FLATPAK_INFO.is_file()


def model_dir():
    """Directory holding the Kokoro voice assets (env override, Flatpak extra-data, or bundled)."""
    override = os.environ.get('FOLIO_MODEL_DIR')
    if override:
        return Path(override)
    if in_flatpak() and (FLATPAK_EXTRA / 'kokoro-v1.0.onnx').is_file():
        return FLATPAK_EXTRA
    return ROOT / 'voices/kokoro'


def bangla_model_dir():
    """Directory holding the Bangladeshi VITS ONNX voice assets."""
    override = os.environ.get('FOLIO_BANGLA_MODEL_DIR')
    if override:
        return Path(override)
    if in_flatpak() and (FLATPAK_EXTRA / 'bangladeshi-vits.onnx').is_file():
        return FLATPAK_EXTRA
    return ROOT / 'voices/bangla'


def reclaim_memory():
    """Run Python GC and nudge the OS allocator to release freed native memory."""
    gc.collect()
    if sys.platform.startswith('linux'):
        try:
            ctypes.CDLL('libc.so.6').malloc_trim(0)
        except OSError:
            pass
    elif sys.platform == 'win32':
        try:
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetProcessWorkingSetSize(handle, -1, -1)
        except Exception:
            pass


def process_rss_mb():
    """Current resident set size in MiB, or None if unavailable."""
    if sys.platform.startswith('linux'):
        try:
            pages = int(Path('/proc/self/statm').read_text(encoding='ascii').split()[1])
            return pages * os.sysconf('SC_PAGE_SIZE') / (1024 * 1024)
        except (OSError, ValueError, IndexError):
            pass
    try:
        import psutil
        return psutil.Process().memory_info().rss / (1024 * 1024)
    except Exception:
        return None


def worker_command(module):
    """The program and arguments that run one folio module as a separate process."""
    name = module.rpartition('.')[2]
    if getattr(sys, 'frozen', False):  # -m cannot reach inside a frozen build
        return sys.executable, [WORKER_FLAG, name]
    return sys.executable, ['-m', module]


def hidden_window():
    """subprocess flags that keep a console helper from opening a window on Windows."""
    return subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
