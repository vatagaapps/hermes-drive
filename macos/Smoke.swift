#if SMOKE_TEST
import AppKit

func smokeTest(_ client:Client) {
    DispatchQueue.main.asyncAfter(deadline:.now()+2) {
        precondition(client.language == "ru" && client.rows.count == 1)
        client.state["current"] = "demo"
        client.layoutPage()
        client.display(["rows":[["Name":"Design","IsDir":true],["Name":"Example.txt","IsDir":false,"Size":2048]]],path:[])
        client.table.selectRowIndexes([1],byExtendingSelection:false)
        precondition(client.enabled("download"))
        client.search.stringValue = "Des"
        client.filter()
        precondition(client.rows.count == 1)
        client.beginFolder()
        let editor = client.folderEditor!.currentEditor() as! NSTextView
        precondition(editor.selectedRange().length == (editor.string as NSString).length)
        precondition(editor.string == "Новая папка")
        editor.insertText("Design", replacementRange: editor.selectedRange())
        editor.doCommand(by: #selector(NSResponder.insertNewline(_:)))
        precondition(client.folderEditor != nil && !client.busy)
        editor.doCommand(by: #selector(NSResponder.cancelOperation(_:)))
        precondition(client.folderEditor == nil && client.rows.count == 1 && !client.busy)
        precondition(client.search.stringValue == "Des")
        print("Inline selection, duplicate and cancel OK")
        client.window.close()
        precondition(!client.window.isVisible)
        precondition(client.tray.isVisible && client.tray.button?.image?.isTemplate == true)
        precondition(client.tray.menu?.items.isEmpty == false)
        print("Menu bar after close:",client.tray.button?.window?.frame as Any,client.tray.button?.window?.isVisible as Any)
        precondition(!CommandLine.arguments.contains("--second-copy"), "Second instance started")
        let duplicate = Process()
        duplicate.executableURL = Bundle.main.bundleURL.deletingLastPathComponent()
            .appendingPathComponent("Copy.app/Contents/MacOS/Hermes Drive")
        duplicate.arguments = ["--second-copy"]
        try! duplicate.run()
        DispatchQueue.main.asyncAfter(deadline:.now()+1.5) {
            precondition(!duplicate.isRunning && duplicate.terminationStatus == 0)
            precondition(client.window.isVisible && client.enabled("upload"))
            client.state.removeValue(forKey:"current")
            client.showServers()
            print("AppKit smoke and second-copy reopen OK")
            NSApp.terminate(nil)
        }
    }
}
#endif
