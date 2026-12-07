# Installing Folio on Windows

Folio runs on Windows 10 and 11 on 64-bit PCs, with a CPU and a working audio output. You can run the ready-made program, which needs no Python, or install from source. Once setup is complete, both read, recognize scanned pages, and export audiobooks offline.

## Run the program

1. Download `Folio-<version>-windows-x64.zip` and `SHA256SUMS-windows` from [Folio releases](https://github.com/rafidahad/folio-pdf-reader/releases), or build them from a checkout with `scripts/build_windows.py`.
2. Check the download. `Get-FileHash .\Folio-0.1.0-windows-x64.zip -Algorithm SHA256` must print the value listed in `SHA256SUMS-windows`.
3. Extract the archive and open `Folio.exe` in the new `Folio` folder. The folder needs about 1 GB. Nothing else is installed, so keep the folder where it is.

To add **Folio** to the Start menu and to the **Open with** menu of PDF files, double-click **Add Folio to Start menu.cmd** in the same folder. **Remove Folio from Start menu.cmd** takes both away again.

### Install with Winget

Once a release is published in `microsoft/winget-pkgs`, Windows 10 and 11 users can install and update Folio from PowerShell:

```powershell
winget install rafidahad.Folio
winget upgrade rafidahad.Folio
```

## Install from source

Follow this route to work on the code. Allow around 3 GB of free disk space for the Python environment, installer cache, and voice files. Installation needs internet access for dependencies and about 338 MiB of Kokoro assets.

### 1. Prepare your system

Folio needs Python 3.11–3.13; the narration model does not yet support 3.14. If **uv** is on your PATH, Folio uses it to create a Python 3.12 environment and install packages, downloading its interpreter if needed. Otherwise install Python 3.12 from [python.org](https://www.python.org/downloads/), and confirm that the `py` launcher finds it with `py -3.12 --version`. To choose an interpreter yourself, set `FOLIO_PYTHON` to the path of a suitable `python.exe`. [uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)

### 2. Get the application

```powershell
git clone https://github.com/rafidahad/folio-pdf-reader.git
cd folio-pdf-reader
```

To work on the code, fork the repository first and clone your fork.

### 3. Install and open Folio

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

The installer creates `.venv` in the application folder, installs the pinned application dependencies, downloads and checks the two voice files, and adds **Folio** to the Start menu and to the **Open with** menu for PDF files. You can rerun the installer after an interrupted download.

Open **Folio** from the Start menu, or launch a particular PDF from a terminal.

```powershell
.\run.bat "D:\Books\your book.pdf"
```

## Check the installation

On first launch Folio displays its reading guide. On later launches it restores your last available PDF and viewing position. Playback starts when you press **Space**.

To check the installation, select a line in the reading guide and press **Ctrl+Enter**. You should hear the selected text and see it highlighted. Choose **Read aloud → Read whole PDF** to test both pages. You can repeat this check offline.

## Updating and removing the app

For a source installation, close Folio, run `git pull --ff-only` in the project folder, and rerun `install.ps1`. To remove it, close Folio and run:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall
```

You can then delete the project folder, including its virtual environment and downloaded voices. To remove the program, run **Remove Folio from Start menu.cmd** and delete its folder. Your PDFs and exported books stay wherever you saved them. To also clear preferences and reading positions, remove the `HKEY_CURRENT_USER\Software\FolioReader` key in Registry Editor.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Python version error | Run `py -3.12 --version` or install uv. If a previous install left an incompatible `.venv`, move that directory aside and rerun `install.ps1`. |
| `install.ps1` does not run | Use the full `powershell -ExecutionPolicy Bypass -File install.ps1` command. Windows blocks scripts downloaded from the internet; unblock the file on its Properties dialog. |
| Windows warns about `Folio.exe` | The program is not digitally signed, so Windows cannot vouch for it. Check the SHA-256 value, then choose **More info → Run anyway**. |
| Missing voice or checksum error | Rerun `install.ps1` with internet access. Setup checks both assets against the expected SHA-256 values before using them. |
| Start menu icon missing after moving the folder | Run `install.ps1` or **Add Folio to Start menu.cmd** again from the permanent location. The shortcut and registry entries point there. |
| No sound | Check Folio's volume and the active output device in Windows sound settings. Use **Export audio** to check narration independently of that device. |
| A window about a new version opens | Folio asks the project's releases page for a newer version when it starts, at most once a day. Clear **Check for updates when Folio starts** in that window. |
| A window says Folio was updated | Folio shows it once after its files were replaced by a newer build, with the list of changes. It does not come back until the next update. |
