#!/bin/bash
# Builds the image and packs it with the installer into dist/unraid/: the folder that is copied to
# the Unraid share. Copying is left to you; nothing outside this repository is touched.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' feschtgsport/__init__.py)"
COMMIT="$(git rev-parse --short HEAD)$(git diff --quiet HEAD || echo ' with local changes')"
TARGET="dist/unraid"

docker build --platform linux/amd64 --provenance=false -t feschtgsport:local .
scripts/smoke-test.sh feschtgsport:local

rm -rf "$TARGET"
mkdir -p "$TARGET"
docker save feschtgsport:local | gzip > "$TARGET/feschtgsport-image.tar.gz"
cp unraid/install-local.sh "$TARGET/install.sh"
sed "s/VERSION/$VERSION/; s/COMMIT/$COMMIT/" unraid/install-local.README.txt > "$TARGET/README.txt"
(cd "$TARGET" && sha256sum -- * > SHA256SUMS)
echo "Ready in $TARGET ($VERSION, $COMMIT):"
ls -lh "$TARGET"
