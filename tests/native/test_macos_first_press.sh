#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
set -euo pipefail

driver=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../os_adapter/macos" && pwd)
suite=$(mktemp -d "${TMPDIR:-/tmp}/computer-use-first-press.XXXXXXXX")
trap 'rm -rf "$suite"' EXIT

# Use the driver's declared targets and native bridge. The public driver
# manifest can ship independently of its XCTest target.
ln -s "$driver/Sources" "$suite/Sources"
mkdir "$suite/Tests"
ln -s "$driver/Tests/NativeFirstPressActivityTests.swift" "$suite/Tests/"
cp "$driver/Package.swift" "$suite/Package.swift"
cat >> "$suite/Package.swift" <<'SWIFT'

if !package.targets.contains(where: { $0.name == "ComputerUseDriverTests" }) {
    package.targets.append(.testTarget(name: "ComputerUseDriverTests", dependencies: ["ComputerUseDriver"], path: "Tests"))
}
SWIFT
xcrun swift test --package-path "$suite" --filter NativeFirstPressActivityTests "$@"
