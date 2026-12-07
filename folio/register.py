"""List Folio in the current user's Start menu and the Open with menu for PDF files (Windows)."""
import argparse
import ctypes
import os
import subprocess
import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # these commands exist for Windows only
    winreg = None

from .runtime import ICON, ROOT, hidden_window

PROGID = 'Folio.PDF'
CLASSES = r'Software\Classes'
EXTENSIONS = ('.pdf', '.docx', '.md', '.markdown', '.txt')
OPEN_WITH_TEMPLATE = r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}\OpenWithProgids'


def start_menu_link():
    folder = Path(os.environ['APPDATA']) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs'
    return folder / 'Folio.lnk'


def launcher():
    """The program that starts Folio, and the arguments it needs."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable), []
    # Continuous integration installs the dependencies without a project venv.
    venv = ROOT / '.venv' / 'Scripts' / 'pythonw.exe'
    return (venv if venv.is_file() else Path(sys.executable).with_name('pythonw.exe')), [ROOT / 'folio.pyw']


def quoted(path):
    return f'"{path}"'


def powershell_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def create_link(program, arguments):
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut({link}); "
        "$s.TargetPath = {program}; $s.Arguments = {arguments}; "
        "$s.WorkingDirectory = {folder}; $s.IconLocation = {icon}; "
        "$s.Description = 'PDF audio reader'; $s.Save()"
    ).format(link=powershell_quote(start_menu_link()), program=powershell_quote(program),
             arguments=powershell_quote(' '.join(map(quoted, arguments))), folder=powershell_quote(ROOT),
             icon=powershell_quote(ICON))
    subprocess.run(['powershell', '-NoProfile', '-Command', script], check=True,
                   creationflags=hidden_window())


def delete_tree(root, path):
    """Delete a registry key and its subkeys; missing keys are already gone."""
    try:
        with winreg.OpenKey(root, path) as key:
            subkeys = []
            while True:
                try:
                    subkeys.append(winreg.EnumKey(key, len(subkeys)))
                except OSError:
                    break
    except FileNotFoundError:
        return
    for subkey in subkeys:
        delete_tree(root, path + '\\' + subkey)
    winreg.DeleteKey(root, path)


def register(remove=False):
    link = start_menu_link()
    if remove:
        link.unlink(missing_ok=True)
        delete_tree(winreg.HKEY_CURRENT_USER, CLASSES + '\\' + PROGID)
        for ext_name in EXTENSIONS:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, OPEN_WITH_TEMPLATE.format(ext=ext_name)) as ext:
                try:
                    winreg.DeleteValue(ext, PROGID)
                except FileNotFoundError:
                    pass
        return
    program, arguments = launcher()
    command = ' '.join([quoted(program), *map(quoted, arguments), '"%1"'])
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLASSES + '\\' + PROGID) as key:
        winreg.SetValueEx(key, None, 0, winreg.REG_SZ, 'Folio')
        # The Open with menu names an entry after its program, and Folio's is pythonw.exe
        # when it runs from a source checkout.
        with winreg.CreateKey(key, 'Application') as app:
            winreg.SetValueEx(app, 'ApplicationName', 0, winreg.REG_SZ, 'Folio')
        with winreg.CreateKey(key, 'DefaultIcon') as icon:
            winreg.SetValueEx(icon, None, 0, winreg.REG_SZ, str(ICON))
        with winreg.CreateKey(key, r'shell\open\command') as shell:
            winreg.SetValueEx(shell, None, 0, winreg.REG_SZ, command)
    for ext_name in EXTENSIONS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, OPEN_WITH_TEMPLATE.format(ext=ext_name)) as ext:
            winreg.SetValueEx(ext, PROGID, 0, winreg.REG_NONE, b'')
    create_link(program, arguments)


def report(message):
    if getattr(sys, 'frozen', False):  # the program has no console to print to
        ctypes.windll.user32.MessageBoxW(None, message, 'Folio', 0x40)
    else:
        print(message)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uninstall', action='store_true')
    options = parser.parse_args(argv)
    if winreg is None:
        raise SystemExit('Folio registers itself through the Windows registry; use scripts/desktop.py on Linux.')
    register(options.uninstall)
    if options.uninstall:
        report('Removed Folio from the Start menu and the Open with menu for PDF files.')
    else:
        report('Folio is in the Start menu and the Open with menu for PDF files.')


if __name__ == '__main__':
    main()
