// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "ScreenSharingConnector", platforms: [.macOS(.v14)],
    products: [.executable(name: "DesktopConnector", targets: ["DesktopConnector"])],
    targets: [
        .target(name: "ARDLogin", linkerSettings: [.linkedFramework("Security")]),
        .executableTarget(name: "DesktopConnector", dependencies: ["ARDLogin"]),
        .testTarget(name: "DesktopConnectorTests", dependencies: ["DesktopConnector"])
    ])
