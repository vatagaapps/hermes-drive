#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build dist/rc7
stage=$(mktemp -d "$PWD/build/rc.XXXXXX")
ln -s "$PWD/.venv" "$stage/.venv"
cp -R *.py build-mac.sh locales licenses LICENSE installer "$stage/"
(cd "$stage" && VERSION=0.6.0 ./build-mac.sh)
cp "$stage/dist/Hermes Drive.pkg" dist/rc7/Hermes-Drive-0.6.0-rc.7.pkg
cd dist/rc7
ditto "$stage/dist/Hermes Drive.app" 'Hermes Drive RC.app'
codesign --verify --deep --strict 'Hermes Drive RC.app'
ditto -c -k --sequesterRsrc --keepParent 'Hermes Drive RC.app' Hermes-Drive-0.6.0-rc.7.zip
shasum -a 256 Hermes-Drive-0.6.0-rc.7.{pkg,zip} > SHA256SUMS
shasum -a 256 -c SHA256SUMS
