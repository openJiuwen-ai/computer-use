#!/bin/bash
# Build the standalone app without importing or building the Computer Use SDK.
set -eu
cd "$(dirname "$0")"
swift build -c release --product DesktopConnector
bin_dir=$(swift build -c release --show-bin-path)
app="$PWD/.build/Desktop Connector.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
install -m 755 "$bin_dir/DesktopConnector" "$app/Contents/MacOS/DesktopConnector"
install -m 644 Resources/Info.plist "$app/Contents/Info.plist"
install -m 644 Resources/*.png "$app/Contents/Resources/"
codesign --force --options runtime --sign "${CONNECTOR_SIGN_IDENTITY:--}" "$app"
codesign --verify --strict "$app"
printf '%s\n' "$app"
