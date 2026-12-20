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
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest
VERSION="${tag#v}" ./build-mac.sh
./package-mac.sh 'dist/Hermes Drive.app' "dist/Hermes-Drive-$tag-macos-arm64.dmg"
