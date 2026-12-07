"""Generate Winget 1.6.0 manifests for a Folio portable Windows x64 zip release.

Usage:
    python3 scripts/winget_manifests.py --version 0.2.0 --sha256 <64-hex-sha256>
    python3 scripts/winget_manifests.py --version 0.2.0 --sums dist/windows/SHA256SUMS-windows
"""
import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ID = 'rafidahad.Folio'
REPO = 'rafidahad/folio-pdf-reader'
SCHEMA_VERSION = '1.6.0'


def read_sha256_from_sums(sums_path, version):
    expected_name = f'Folio-{version}-windows-x64.zip'
    for line in Path(sums_path).read_text(encoding='utf-8').splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].lstrip('*') == expected_name:
            return parts[0]
    raise SystemExit(f'Could not find {expected_name} in {sums_path}.')


def render_manifests(version, sha256):
    version = version.lstrip('v')
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise SystemExit(f'Expected semantic version X.Y.Z, got: {version}')
    sha256 = sha256.strip().upper()
    if not re.fullmatch(r'[0-9A-F]{64}', sha256):
        raise SystemExit(f'Expected 64-character SHA-256 hex digest, got: {sha256}')

    tag = f'v{version}'
    url = f'https://github.com/{REPO}/releases/download/{tag}/Folio-{version}-windows-x64.zip'

    version_yaml = (
        f'# yaml-language-server: $schema=https://aka.ms/winget-manifest.version.{SCHEMA_VERSION}.schema.json\n'
        f'PackageIdentifier: {PACKAGE_ID}\n'
        f'PackageVersion: {version}\n'
        f'DefaultLocale: en-US\n'
        f'ManifestType: version\n'
        f'ManifestVersion: {SCHEMA_VERSION}\n'
    )

    installer_yaml = (
        f'# yaml-language-server: $schema=https://aka.ms/winget-manifest.installer.{SCHEMA_VERSION}.schema.json\n'
        f'PackageIdentifier: {PACKAGE_ID}\n'
        f'PackageVersion: {version}\n'
        f'InstallerType: zip\n'
        f'NestedInstallerType: portable\n'
        f'NestedInstallerFiles:\n'
        f'  - RelativeFilePath: Folio\\Folio.exe\n'
        f'    PortableCommandAlias: folio\n'
        f'Installers:\n'
        f'  - Architecture: x64\n'
        f'    InstallerUrl: {url}\n'
        f'    InstallerSha256: {sha256}\n'
        f'ManifestType: installer\n'
        f'ManifestVersion: {SCHEMA_VERSION}\n'
    )

    locale_yaml = (
        f'# yaml-language-server: $schema=https://aka.ms/winget-manifest.defaultLocale.{SCHEMA_VERSION}.schema.json\n'
        f'PackageIdentifier: {PACKAGE_ID}\n'
        f'PackageVersion: {version}\n'
        f'PackageLocale: en-US\n'
        f'Publisher: Mohammad Rafid Ahad\n'
        f'PublisherUrl: https://github.com/rafidahad\n'
        f'PublisherSupportUrl: https://github.com/{REPO}/issues\n'
        f'PackageName: Folio\n'
        f'PackageUrl: https://github.com/{REPO}\n'
        f'License: AGPL-3.0-only\n'
        f'LicenseUrl: https://github.com/{REPO}/blob/main/LICENSE\n'
        f'ShortDescription: Offline PDF reader with synchronized neural narration, local OCR, and chaptered audiobook export\n'
        f'Tags:\n'
        f'  - audiobook\n'
        f'  - ocr\n'
        f'  - offline\n'
        f'  - pdf\n'
        f'  - pdf-reader\n'
        f'  - tts\n'
        f'ReleaseNotesUrl: https://github.com/{REPO}/releases/tag/{tag}\n'
        f'ManifestType: defaultLocale\n'
        f'ManifestVersion: {SCHEMA_VERSION}\n'
    )

    return {
        f'{PACKAGE_ID}.yaml': version_yaml,
        f'{PACKAGE_ID}.installer.yaml': installer_yaml,
        f'{PACKAGE_ID}.locale.en-US.yaml': locale_yaml,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True, help='Release version, e.g. 0.2.0')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--sha256', help='SHA-256 checksum of Folio-<version>-windows-x64.zip')
    group.add_argument('--sums', help='Path to SHA256SUMS-windows')
    parser.add_argument('--out', default=str(ROOT / 'dist/winget'),
                        help='Output root directory (default: dist/winget)')
    args = parser.parse_args()

    version = args.version.lstrip('v')
    sha256 = args.sha256 or read_sha256_from_sums(args.sums, version)
    files = render_manifests(version, sha256)

    dest = Path(args.out) / 'manifests/r/rafidahad/Folio' / version
    dest.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (dest / name).write_text(content, encoding='utf-8')
    print(f'Wrote Winget manifests to {dest}')


if __name__ == '__main__':
    main()
