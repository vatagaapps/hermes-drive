#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYINSTALLER_CONFIG_DIR="$PWD/build/pyinstaller"
version=${VERSION:-0.6.0}
mkdir -p build dist
stdlib=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
cp "$stdlib/LICENSE.txt" build/Python.txt
stage=$(mktemp -d build/native.XXXXXX)
app="$stage/Hermes Drive.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp macos/Info.plist "$app/Contents/"
cp macos/Hermes.icns "$app/Contents/Resources/"
cp -R locales licenses "$app/Contents/Resources/"
cp LICENSE build/Python.txt "$app/Contents/Resources/licenses/"
swiftc -swift-version 5 -target arm64-apple-macos13.0 -module-cache-path build/SwiftCache \
  macos/*.swift -o "$app/Contents/MacOS/Hermes Drive"
.venv/bin/pyinstaller --noconfirm --onedir --console --name DriveCore --exclude-module PySide6 \
  --distpath build/core-dist --add-data "locales:locales" --add-binary ".venv/bin/rclone:." mac_core.py
ditto build/core-dist/DriveCore "$app/Contents/Resources/Core"
plutil -replace CFBundleShortVersionString -string "$version" "$app/Contents/Info.plist"
plutil -replace CFBundleVersion -string "$version" "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
if [[ -e "dist/Hermes Drive.app" ]]; then
  backup=$(mktemp -d build/previous.XXXXXX)
  mv "dist/Hermes Drive.app" "$backup/"
fi
ditto "$app" "dist/Hermes Drive.app"
pkgbuild --analyze --root "$stage" build/components.plist
.venv/bin/python - <<'PYTHON'
import plistlib
from pathlib import Path
path = Path('build/components.plist')
items = plistlib.loads(path.read_bytes())
for item in items:
    item['BundleIsRelocatable'] = False
path.write_bytes(plistlib.dumps(items))
PYTHON
pkgbuild --root "$stage" --component-plist build/components.plist --install-location /Applications \
  --identifier app.hermesdrive.desktop --version "$version" build/HermesDriveComponent.pkg
productbuild --distribution installer/Distribution.xml --package-path build \
  --resources installer/resources 'dist/Hermes Drive.pkg'
