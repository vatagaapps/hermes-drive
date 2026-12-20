#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
app=${1:-dist/Hermes Drive.app}
test -x "$app/Contents/Resources/Core/DriveCore"
if find "$app" \( -iname '*pyside*' -o -name 'Qt*.framework' \) | grep -q .; then
  echo "Unexpected Qt dependency" >&2
  exit 1
fi
tmp=$(mktemp -d "$PWD/build/smoke.XXXXXX")
mkdir -p "$tmp/home/.hermes-drive" "$tmp/Test.app/Contents/MacOS"
echo '{"servers":{"demo":{"name":"Demo","cloud":true,"host":"https://demo.agents.nousresearch.com/","root":"/workspace","favorite":true}},"language":"ru","default":"demo"}' > "$tmp/home/.hermes-drive/profile.json"
ln -s "$(cd "$app" && pwd)/Contents/Resources" "$tmp/Test.app/Contents/Resources"
cp macos/Info.plist "$tmp/Test.app/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string app.hermesdrive.smoke "$tmp/Test.app/Contents/Info.plist"
swiftc -swift-version 5 -D SMOKE_TEST -target arm64-apple-macos13.0 -module-cache-path build/SwiftCache macos/*.swift -o "$tmp/Test.app/Contents/MacOS/Hermes Drive"
cp -R "$tmp/Test.app" "$tmp/Copy.app"
HOME="$tmp/home" "$tmp/Test.app/Contents/MacOS/Hermes Drive"
