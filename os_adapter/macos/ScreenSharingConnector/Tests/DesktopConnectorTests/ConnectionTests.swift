// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import XCTest
@testable import DesktopConnector

final class ConnectionTests: XCTestCase {
    func testTimeoutBeforeRegistrationStopsTheLaunchedInstance() async {
        let id = UUID()
        var stopped = false
        do {
            _ = try await ControlClient.connect(
                "B", send: { _ in nil }, launch: { _ in .init(id: id) { stopped = true } }, startupTimeout: .zero)
            XCTFail("A missing control port cannot report a connected desktop.")
        } catch {
            XCTAssertEqual((error as? ConnectorError)?.connectionID, id)
        }
        XCTAssertTrue(stopped)
    }

    func testLoginTimeoutCleansUpOnlyTheOwnerLaunchedByThisCall() async {
        for existing in [false, true] {
            let id = UUID()
            var launched = false
            var stopped = false
            let pending = Reply(status: Status(state: .connecting, account: "B", connectionID: id))
            do {
                _ = try await ControlClient.connect(
                    "B", send: { _ in existing || launched ? pending : nil },
                    launch: { _ in
                        launched = true
                        return .init(id: id) { stopped = true }
                    }, loginTimeout: .zero)
                XCTFail("Pending login must time out.")
            } catch {
                XCTAssertEqual((error as? ConnectorError)?.connectionID, id)
            }
            XCTAssertEqual(stopped, !existing)
        }
    }

    func testConcurrentLaunchKeepsTheWinnerAndReapsItsOwnInstance() async throws {
        let winner = UUID(), other = UUID()
        var launched = false
        var stopped = false
        let result = try await ControlClient.connect(
            "B", send: { _ in
                launched ? Reply(status: Status(state: .connected, account: "B", connectionID: winner)) : nil
            }, launch: { _ in
                launched = true
                return .init(id: other) { stopped = true }
            })
        XCTAssertEqual(result.connectionID, winner)
        XCTAssertTrue(stopped)
    }

    func testCleanupFailureIncludesConnectionIDAndBothErrors() async {
        let id = UUID()
        var launched = false
        do {
            _ = try await ControlClient.connect(
                "B", send: { _ in
                    if launched { throw ConnectorError("control port unavailable") }
                    return nil
                }, launch: { _ in
                    launched = true
                    return .init(id: id) { throw ConnectorError("owner is still present") }
                })
            XCTFail("The launcher must report an unconfirmed cleanup.")
        } catch {
            XCTAssertEqual((error as? ConnectorError)?.connectionID, id)
            XCTAssertTrue(error.localizedDescription.contains("control port unavailable"))
            XCTAssertTrue(error.localizedDescription.contains("owner is still present"))
        }
    }

    func testServerPIDFromLegacyAndCurrentNetstatLayouts() {
        let legacy = """
            Proto Recv-Q Send-Q Local Address Foreign Address (state) rhiwat shiwat pid epid state options
            tcp4 0 0 127.0.0.1.55295 127.0.0.1.5900 ESTABLISHED 1024 1024 777 0 0x0102 0
            tcp4 0 0 127.0.0.1.5900 127.0.0.1.55295 ESTABLISHED 1024 1024 123 456 0x0102 0
            """
        let current = """
            Active Internet connections (including servers)
            Proto Recv-Q Send-Q Local Address Foreign Address (state) rxbytes txbytes rhiwat shiwat process:pid state options
            tcp4 0 0 127.0.0.1.5900 127.0.0.1.55295 CLOSE_WAIT 12 16 1024 1024 screensharingd:333 00082 0
            tcp4 0 0 127.0.0.1.5900 127.0.0.1.55295 ESTABLISHED 12 16 1024 1024 screensharingd:456 00082 0
            """
        XCTAssertEqual(Wire.serverPID(in: legacy, clientPort: 55295), 123)
        XCTAssertEqual(Wire.serverPID(in: current, clientPort: 55295), 456)
        XCTAssertNil(Wire.serverPID(in: current, clientPort: 55296))
        XCTAssertNil(Wire.serverPID(in: current.replacingOccurrences(of: "process:pid", with: "epid"), clientPort: 55295))
    }
}
