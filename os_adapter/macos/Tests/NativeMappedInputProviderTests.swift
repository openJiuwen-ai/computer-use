// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Darwin
import XCTest
@testable import ComputerUseDriver

final class NativeMappedInputProviderTests: XCTestCase {
    @MainActor func testQualificationFollowsExecutableMappingInsteadOfApplicationBundleOrBuild() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: directory) }
        // The probe exports no constructors and does not start any application or send input.
        let image = directory.appendingPathComponent("libvclplug_osxlo.dylib")
        let source = directory.appendingPathComponent("fixture.c")
        try Data("void *create_SalInstance(void) { return 0; }".utf8).write(to: source)
        let compiler = Process()
        compiler.executableURL = URL(fileURLWithPath: "/usr/bin/clang")
        compiler.arguments = ["-dynamiclib", source.path, "-o", image.path]
        try compiler.run()
        compiler.waitUntilExit()
        XCTAssertEqual(compiler.terminationStatus, 0)
        RequestDiagnostics.$id.withValue(40) {
            XCTAssertFalse(NativeMappedInputProvider.aquaVCL.isLoaded(in: process))
            XCTAssertFalse(NativeMappedInputProvider.aquaVCL.isLoaded(in: process))
        }
        let loaded = try XCTUnwrap(dlopen(image.path, RTLD_NOW | RTLD_LOCAL))
        defer { dlclose(loaded) }
        RequestDiagnostics.$id.withValue(41) {
            XCTAssertTrue(NativeMappedInputProvider.aquaVCL.isLoaded(in: process))
            XCTAssertFalse(NativeMappedInputProvider.qtCocoa.isLoaded(in: process))
        }
    }
}
