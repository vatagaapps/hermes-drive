#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
tag=${1:?Expected vMAJOR.MINOR.PATCH}
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 2
[[ $(uname -m) == arm64 ]] || exit 3
archive=.venv/rclone.zip
if [[ ! -f "$archive" ]]; then
  curl -fSL --retry 3 https://downloads.rclone.org/v1.70.3/rclone-v1.70.3-osx-arm64.zip -o "$archive"
fi
echo "14a9c5eb9f699a749470c898974412092eee204d74d3395486e3307c255021f7  $archive" | shasum -a 256 -c -
unzip -jo "$archive" '*/rclone' -d .venv/bin
node installer/test.js
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest
VERSION="${tag#v}" ./build-mac.sh
cd dist
base="Hermes-Drive-$tag-macos-arm64"
cp 'Hermes Drive.pkg' "$base.pkg"
ditto -c -k --sequesterRsrc --keepParent 'Hermes Drive.app' "$base.zip"
unzip -tq "$base.zip"
for file in "$base.pkg" "$base.zip"; do
  shasum -a 256 "$file" > "$file.sha256"
  shasum -a 256 -c "$file.sha256"
done
cat "$base.pkg.sha256" "$base.zip.sha256" > SHA256SUMS
shasum -a 256 -c SHA256SUMS
