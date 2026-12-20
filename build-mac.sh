#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYINSTALLER_CONFIG_DIR="$PWD/build/pyinstaller"
version=${VERSION:-0.4.0}
.venv/bin/python make_icon.py
stdlib=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
cp "$stdlib/LICENSE.txt" build/Python.txt
iconutil -c icns build/Hermes.iconset
swiftc -swift-version 6 -module-cache-path build/SwiftCache Portal.swift -o build/Portal
.venv/bin/pyinstaller --add-binary "build/Portal:." --noconfirm --windowed --name 'Hermes Drive' --icon build/Hermes.icns \
  --add-data "locales:locales" --add-data "licenses:licenses" --add-data "LICENSE:licenses" --add-data "build/Python.txt:licenses" \
  --osx-bundle-identifier app.hermesdrive.desktop --add-binary ".venv/bin/rclone:." main.py
app="dist/Hermes Drive.app"
plutil -replace CFBundleShortVersionString -string "$version" "$app/Contents/Info.plist"
plutil -replace CFBundleVersion -string "$version" "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict 'dist/Hermes Drive.app'
stage=$(mktemp -d build/stage.XXXXXX)
ditto 'dist/Hermes Drive.app' "$stage/Hermes Drive.app"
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
