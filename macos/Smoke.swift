#if SMOKE_TEST
import AppKit

func smokeTest(_ client:Client) {
    DispatchQueue.main.asyncAfter(deadline:.now()+2) {
        precondition(client.language == "ru" && client.rows.count == 1)
        precondition(client.window.title == "Серверы Hermes Agent")
        client.state["current"] = "demo"
        client.layoutPage()
        client.display(["rows":[
            ["Name":"Design","IsDir":true],
            ["Name":"File10","Size":20,"ModifiedAt":20],
            ["Name":"File2","Size":1000,"ModifiedAt":30],
            ["Name":"File1","Size":120,"ModifiedAt":10]
        ]],path:[])
        client.table.selectRowIndexes([1,3],byExtendingSelection:false)
        for (index, expected) in [["File1","File2","File10"],["File10","File1","File2"],["File1","File10","File2"]].enumerated() {
            let descriptor = client.table.tableColumns[index].sortDescriptorPrototype!
            for ascending in [true,false] {
                let sort = ascending ? descriptor : descriptor.reversedSortDescriptor as! NSSortDescriptor
                client.table.sortDescriptors = [sort]
                precondition(client.rows.first?.text("Name") == "Design")
                precondition(client.rows.dropFirst().map { $0.text("Name") } == (ascending ? expected : Array(expected.reversed())))
                precondition(Set(client.selection.map { $0.text("Name") }) == Set(["File1","File10"]))
            }
        }
        print("Native column sort and selection OK")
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
