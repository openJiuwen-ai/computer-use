import XCTest
@testable import ComputerUseDriver

final class AgentPointerHandoffTests: XCTestCase {
    func testTaskCoversPlanningAndLongGapsButEndsOnStop() {
        var state = AgentPointerVisibility(task: true)
        state.input(at: 0)
        XCTAssertEqual(state.mode(at: 120, holding: false), .agent)
        XCTAssertTrue(state.motion(source: 0, driver: 51, at: 121))
        XCTAssertEqual(state.mode(at: 121.1, holding: false), .user)
        XCTAssertEqual(state.mode(at: 122.1, holding: false), .agent)
        state.cancel()
        XCTAssertEqual(state.mode(at: 123, holding: false), .idle)
    }

    func testOnlyLatestInputCanAcquireAfterThePreviousPanelRetires() throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try Data().write(to: file)
        defer { try? FileManager.default.removeItem(at: file) }
        let ax = AgentPointerLease(path: file.path, owner: 11)
        let screen = AgentPointerLease(path: file.path, owner: 22)
        ax.request()
        XCTAssertTrue(ax.acquire())
        screen.request()
        XCTAssertFalse(ax.current)
        XCTAssertFalse(screen.acquire())
        ax.release()
        XCTAssertFalse(ax.acquire())
        XCTAssertTrue(screen.acquire())
        screen.release()
    }

    func testOnlyGlobalInputRequestsAnIntervalAndConsecutiveCommandsExtendIt() {
        var state = AgentPointerVisibility()
        XCTAssertEqual(state.mode(at: 0, holding: true), .idle)
        state.input(at: 1)
        XCTAssertEqual(state.mode(at: 1.7, holding: false), .agent)
        state.input(at: 1.72)
        XCTAssertEqual(state.mode(at: 2, holding: false), .agent)
        XCTAssertEqual(state.mode(at: 2.5, holding: false), .idle)
        state.cancel()
        XCTAssertEqual(state.mode(at: 2.51, holding: true), .idle)
    }

    func testUserTakesOverDuringDragAndRepaintCannotTakeBackControl() {
        var state = AgentPointerVisibility()
        state.input(at: 2)
        XCTAssertFalse(state.motion(source: 51, driver: 51, at: 3))
        XCTAssertEqual(state.mode(at: 4, holding: true), .agent)
        XCTAssertTrue(state.motion(source: 0, driver: 51, at: 4.2))
        XCTAssertEqual(state.mode(at: 4.2, holding: true), .user)
        state.input(at: 4.8)
        XCTAssertEqual(state.mode(at: 5.3, holding: true), .user)
        XCTAssertEqual(state.mode(at: 6, holding: true), .idle)
        state.input(at: 6.1)
        XCTAssertEqual(state.mode(at: 6.1, holding: false), .agent)
    }

    func testRepeatedMotionExtendsUserPriorityAcrossStopAndNextInput() {
        var state = AgentPointerVisibility()
        state.input(at: 1)
        XCTAssertTrue(state.motion(source: 22, driver: 51, at: 1.1))
        XCTAssertTrue(state.motion(source: 0, driver: 51, at: 1.9))
        state.cancel()
        state.input(at: 2.3)
        XCTAssertEqual(state.mode(at: 2.4, holding: false), .user)
        state.input(at: 2.95)
        XCTAssertEqual(state.mode(at: 3, holding: false), .agent)
        XCTAssertEqual(state.mode(at: 69, holding: true), .idle)
    }
}
