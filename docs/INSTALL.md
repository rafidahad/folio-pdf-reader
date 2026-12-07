# Installing Folio on Linux

Folio runs in a graphical x86-64 Linux session with a CPU and a working audio output. Setup needs internet access once to download dependencies and about 338 MiB of Kokoro voice assets. After setup, you can disconnect and read, recognize scanned pages, and export audiobooks.

## Option A: Install with Flatpak (one command, all libraries included)

If your desktop has [Flatpak](https://flatpak.org/setup/), this bundles Python, Qt, and all desktop libraries automatically without installing system packages:

```bash
flatpak install --user https://rafidahad.github.io/folio-pdf-reader/io.github.rafidahad.Folio.flatpakref
```

During installation, Flatpak downloads and SHA-256 verifies the Kokoro voice files automatically. Once installed, Folio runs offline with no network permission.

Update later with `flatpak update` (or your desktop's software center) and remove with:

```bash
flatpak uninstall --user io.github.rafidahad.Folio
```

## Option B: One-line installer (no Flatpak or Git required)

```bash
curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh
```

The installer downloads the latest numbered release, checks `SHA256SUMS`, installs into `~/.local/opt/folio`, provisions Python 3.11 via **uv** if needed, adds **Folio** to your app menu, and links `~/.local/bin/folio`. Re-running the same command updates Folio while keeping your already-verified voice models. To remove it:

```bash
curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh -s -- --uninstall
```

## Option C: Manual or Git installation

Allow around 3 GB of free disk space for the Python environment, installer cache, and voice files.

### 1. Prepare your system

On Ubuntu 24.04, the distribution Python is suitable. Install the following packages in a terminal.

```bash
sudo apt update
sudo apt install python3 python3-venv git libgl1 libegl1 libxcb-cursor0 libxkbcommon-x11-0 libpulse0 libva-drm2
```

On other distributions, use Python 3.11, 3.12, or 3.13 with venv and pip, or use **uv**. If uv is on your PATH, Folio uses it to create a Python 3.11 environment and install packages. Otherwise the installer uses your system's `python3`. To select a specific interpreter on the venv/pip route, run `FOLIO_PYTHON=python3.11 ./install.sh`. Install Folio as your regular user. [uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)

### 2. Get the application

**From a numbered release.** Open [Folio releases](https://github.com/rafidahad/folio-pdf-reader/releases), choose a version, and download its `folio-<version>.tar.gz` and `SHA256SUMS` assets to the same folder. For version 0.1.0, run the following commands from that download folder.

```bash
sha256sum -c SHA256SUMS
mkdir -p ~/.local/opt
tar -xzf folio-0.1.0.tar.gz -C ~/.local/opt
cd ~/.local/opt/folio-0.1.0
```

**From Git.** Use this route to follow development or contribute patches.

```bash
mkdir -p ~/.local/opt
git clone https://github.com/rafidahad/folio-pdf-reader.git ~/.local/opt/folio-pdf-reader
cd ~/.local/opt/folio-pdf-reader
```

### 3. Install and open Folio

```bash
./install.sh
```

The installer creates `.venv` in the application folder, installs the pinned application dependencies, downloads and checks the two voice files, and adds the Folio icon and launcher to your user account. The English OCR data and reading guide come with the source. You can rerun the installer after an interrupted download.

Open **Folio** from your desktop's applications menu. A book-and-wave icon identifies the window in the dock or taskbar. You can pin the running app using your desktop's usual **Add to Favorites** or **Pin** command. Folio also appears under **Open With** for PDF files. You can launch a particular PDF from a terminal.

```bash
./run.sh "/path/to/your book.pdf"
```

On first launch Folio displays its reading guide. On later launches it restores your last available PDF and viewing position. Playback starts when you press **Space**.

To check the installation, select a line in the included reading guide and press **Ctrl+Enter**. You should hear the selected text and see it highlighted. Choose **Read aloud → Read whole PDF** to test both pages. You can repeat this check offline.

## Updating and removing the app

For Git installations, close Folio, run `git pull --ff-only` in the project folder, then rerun `./install.sh`. For numbered releases, extract the new version into its own folder and run its installer. The launcher will point to the new version. Existing verified files in `voices/kokoro/` can be copied to the new folder before installation to save download time.

To uninstall, close Folio and run the following from the current installation folder.

```bash
./install.sh --uninstall
```

This removes the per-user app entry and icon. You can then delete that installation folder, including its virtual environment and downloaded voices. Your PDFs and exported books stay wherever you saved them. To also clear preferences and reading positions, remove `FolioReader/Folio.conf` from `~/.config` or your `XDG_CONFIG_HOME` directory.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Python version or venv error | Check `python3 --version`, install the matching venv package, or install uv. If a previous install left an incompatible `.venv`, move that directory aside and rerun setup. |
| Qt reports a missing xcb or OpenGL library | Install the desktop libraries in step 1 and run from your graphical session. On another distribution, use the packages that supply the missing library. |
| Missing voice or checksum error | Rerun `./install.sh` with internet access. Setup checks both assets against the expected SHA-256 values before using them. |
| App menu icon missing after moving the folder | Rerun the installer from its permanent location and reopen Folio. Launcher files go under `applications/` and icons under `icons/hicolor/` inside your user data directory, usually `~/.local/share`. |
| No sound | Check Folio's volume and the active output device in desktop sound settings. Use **Export audio** to check narration independently of that device. |
| A window about a new version opens | Folio asks the project's releases page for a newer version when it starts, at most once a day. Clear **Check for updates when Folio starts** in that window. |
