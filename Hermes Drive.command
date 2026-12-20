#!/bin/zsh
set -eu
cd "${0:A:h}"
./build-mac.sh
open "dist/Hermes Drive.app"
