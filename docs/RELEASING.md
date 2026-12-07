# Releasing Folio

A release contains a versioned source archive, the English OCR data, Linux one-line and Flatpak installers, SHA-256 checksums, and a Windows program. The installers fetch the verified Kokoro model files during setup. A maintainer with repository write access can publish a release with Git and the GitHub CLI.

## One-time repository setup

### Self-hosted Flatpak repository (GitHub Pages)

1. In GitHub **Settings → Pages**, set **Source** to **GitHub Actions**.
2. Create a dedicated signing key and upload it as the `FLATPAK_GPG_KEY` repository secret so users can install with a single `flatpak install --user ...flatpakref` command and verify updates automatically:

```bash
export GNUPGHOME="$(mktemp -d)"
chmod 700 "$GNUPGHOME"
gpg --batch --passphrase '' --quick-generate-key "Folio Flatpak Repo <noreply@users.noreply.github.com>" rsa4096 sign never
gpg --armor --export-secret-keys | gh secret set FLATPAK_GPG_KEY
rm -rf "$GNUPGHOME"
```

### Windows Package Manager (Winget)

1. After publishing your first Windows zip release, generate the initial Winget manifests and submit them once to `microsoft/winget-pkgs`:

```bash
python3 scripts/winget_manifests.py --version 0.2.0 --sums dist/windows/SHA256SUMS-windows
```

2. Fork `microsoft/winget-pkgs` under your GitHub account, create a classic Personal Access Token with `public_repo` scope, and save it as the `WINGET_TOKEN` repository secret. Future published releases will open Winget update PRs automatically via `.github/workflows/winget.yml`.

## Prepare the version

1. Set the new version in `folio/__init__.py`. Add its user-visible changes to `CHANGELOG.md`, add a matching `<release>` entry to `packaging/flatpak/io.github.rafidahad.Folio.metainfo.xml`, and update any version-specific examples in the install guide.
2. If `requirements.txt` changed, regenerate the pinned offline Flatpak wheel list:

```bash
python3 scripts/update_flatpak_deps.py
```

3. Run the test suite and merge the release commit to `main`. Check the **Checks** workflow for that commit. Its **Folio-windows** artifact holds the Windows program built from that commit; on Windows, `scripts/build_windows.py` builds the same archive from a checkout.
4. Set the tag to the version being released. These examples use the first release.

```bash
git switch main
git pull --ff-only
tag=v0.1.0
git tag -a "$tag" -m "Folio ${tag#v}"
./scripts/package-release.sh "$tag"
(cd dist && sha256sum -c SHA256SUMS)
```

The packaging script builds from the tagged Git tree. Local PDFs, downloaded models, and uncommitted work stay out of the archive.

## Test what users will download

Extract the archive into a fresh folder, run its installer, and launch Folio from the app menu. Test a text selection, page-to-page narration, an image-only page, and an M4B export. Check that **Open With** on a PDF starts Folio and that removing the launcher works. Use a separate user account or temporary `XDG_DATA_HOME` for registration tests on your development machine. On Windows, extract `Folio-<version>-windows-x64.zip` into a fresh folder, open `Folio.exe`, and repeat the same checks.

## Publish on GitHub

```bash
git push origin "refs/tags/$tag"
gh run download --branch main --name Folio-windows --dir dist/windows
gh release create "$tag" "dist/folio-${tag#v}.tar.gz" dist/SHA256SUMS dist/install-linux.sh \
  "dist/windows/Folio-${tag#v}-windows-x64.zip" dist/windows/SHA256SUMS-windows \
  --verify-tag --draft --title "Folio ${tag#v}" --generate-notes
```

Open the draft under **Releases**, add the relevant changelog entry and a link to the installation guide, then choose **Publish release**. Publishing the release automatically triggers `.github/workflows/flatpak.yml` (which builds the Flatpak, attaches `Folio-<version>-linux-x86_64.flatpak` and `SHA256SUMS-flatpak`, and updates the GitHub Pages Flatpak repository) and `.github/workflows/winget.yml` (which submits the updated Windows package to Winget once `WINGET_TOKEN` is configured). Download the public archive and checksums and run `sha256sum -c SHA256SUMS` again. For a fix after publication, use a new patch version so people can identify exactly what they installed.
