import AppKit
import Darwin

enum SingleInstance {
    static let identifier = Bundle.main.bundleIdentifier ?? "app.hermesdrive.desktop"
    static let reopen = Notification.Name(identifier + ".showWindow")

    // Keep the descriptor open until process exit. Never unlink a locked inode:
    // subsequent launches must contend for the same file, including after a crash.
    private static var descriptor: Int32 = -1

    static func acquire() throws -> Bool {
        let directory = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support", isDirectory: true)
            .appendingPathComponent(identifier, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
        let path = directory.appendingPathComponent("instance.lock").path
        descriptor = Darwin.open(path, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW | O_EXLOCK | O_NONBLOCK, 0o600)
        if descriptor < 0 {
            let code = errno
            guard code == EWOULDBLOCK else {
                throw NSError(domain: NSPOSIXErrorDomain, code: Int(code), userInfo: [NSFilePathErrorKey: path])
            }
            DistributedNotificationCenter.default().postNotificationName(reopen, object: nil,
                                                                         userInfo: nil, deliverImmediately: true)
            return false
        }

        // A pre-lock release may already be running from another .app location.
        let ownPID = ProcessInfo.processInfo.processIdentifier
        if let old = NSRunningApplication.runningApplications(withBundleIdentifier: identifier)
            .first(where: { $0.processIdentifier != ownPID && $0.isFinishedLaunching && !$0.isTerminated }) {
            // A menu-bar-only instance has no window to activate. Send the
            // normal Launch Services reopen event to that exact app bundle.
            if let bundle = old.bundleURL, FileManager.default.fileExists(atPath: bundle.path) {
                let reopenApp = Process()
                reopenApp.executableURL = URL(fileURLWithPath: "/usr/bin/open")
                reopenApp.arguments = ["-a", bundle.path]
                try reopenApp.run()
                reopenApp.waitUntilExit()
                if reopenApp.terminationStatus == 0 { return false }
            }
            old.activate(options: [.activateAllWindows])
            return false
        }
        return true
    }
}
