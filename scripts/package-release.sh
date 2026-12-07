#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")/.."
tag="${1:?Usage: scripts/package-release.sh vX.Y.Z}"
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo 'Expected a vX.Y.Z tag.' >&2; exit 1; }
version="${tag#v}"
git show "refs/tags/$tag:folio/__init__.py" | grep -Fxq "__version__ = '$version'" || { echo 'Tag and app version must agree.' >&2; exit 1; }
mkdir -p dist
git archive --format=tar.gz --prefix="folio-$version/" --output="dist/folio-$version.tar.gz" "refs/tags/$tag"
(cd dist && sha256sum "folio-$version.tar.gz" > SHA256SUMS)
git show "refs/tags/$tag:scripts/install-linux.sh" > dist/install-linux.sh
chmod +x dist/install-linux.sh
