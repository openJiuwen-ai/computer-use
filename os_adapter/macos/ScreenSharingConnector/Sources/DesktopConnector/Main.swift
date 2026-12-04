// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit

@main struct ConnectorMain {
    @MainActor static func main() async {
        let args = Array(CommandLine.arguments.dropFirst())
        do {
            if args.count == 3, args[0] == "--serve", let id = UUID(uuidString: args[1]) {
                try Credentials.validate(args[2])
                let app = NSApplication.shared
                app.setActivationPolicy(.accessory)
                let owner = Owner(account: args[2], id: id)
                app.delegate = owner
                withExtendedLifetime(owner) { app.run() }
                return
            }
            let request: Request
            switch args.first {
            case "configure" where args.count == 2:
                try Credentials.configure(args[1])
                return
            case "status" where args.count == 1: request = Request(action: .status)
            case "connect" where args.count == 2:
                try Credentials.validate(args[1])
                request = Request(action: .connect, account: args[1])
            case "disconnect" where args.count == 2:
                guard let id = UUID(uuidString: args[1]) else { throw ConnectorError("请输入要断开的连接 ID。") }
                request = Request(action: .disconnect, connectionID: id)
            case nil: return
            default:
                throw ConnectorError(
                    "DesktopConnector configure ACCOUNT | connect ACCOUNT | status | disconnect CONNECTION_ID")
            }
            let state = try await ControlClient.run(request)
            print(String(decoding: try JSONEncoder().encode(state), as: UTF8.self))
        } catch {
            var failure = ["error": error.localizedDescription]
            if let id = (error as? ConnectorError)?.connectionID { failure["connectionID"] = id.uuidString }
            let data = try? JSONEncoder().encode(failure)
            FileHandle.standardError.write((data ?? Data()) + Data([10]))
            exit(1)
        }
    }
}
