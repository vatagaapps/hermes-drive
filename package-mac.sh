#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app=${1:?Expected path to .app}
output=${2:?Expected path to .dmg}
[[ "$output" == *.dmg ]] || exit 2
codesign --verify --deep --strict "$app"
mkdir -p build "$(dirname "$output")"
stage=$(mktemp -d "$PWD/build/image.XXXXXX")
mkdir "$stage/volume"
ditto "$app" "$stage/volume/Hermes Drive.app"
ln -s /Applications "$stage/volume/Applications"
hdiutil create -fs HFS+ -volname "Hermes Drive" -format UDZO \
  -srcfolder "$stage/volume" "$stage/Hermes Drive.dmg"
hdiutil verify "$stage/Hermes Drive.dmg"
mv "$stage/Hermes Drive.dmg" "$output"
cd "$(dirname "$output")"
image=$(basename "$output")
shasum -a 256 "$image" > "$image.sha256"
cp "$image.sha256" SHA256SUMS
shasum -a 256 -c SHA256SUMS
