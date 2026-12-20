#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
rc=16
output="dist/rc$rc"
mkdir -p build "$output"
stage=$(mktemp -d "$PWD/build/rc.XXXXXX")
ln -s "$PWD/.venv" "$stage/.venv"
cp -R macos *.py build-mac.sh locales licenses LICENSE "$stage/"
(cd "$stage" && VERSION=0.6.0 ./build-mac.sh)
app="$output/Hermes Drive RC.app"
if [[ -e "$app" ]]; then
  mv "$app" "$stage/previous.app"
fi
ditto "$stage/dist/Hermes Drive.app" "$app"
./package-mac.sh "$app" "$output/Hermes-Drive-0.6.0-rc.$rc-macos-arm64.dmg"
