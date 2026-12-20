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
        client.window.close()
        client.show()
        client.state.removeValue(forKey:"current")
        client.showServers()
        print("AppKit smoke OK")
        NSApp.terminate(nil)
    }
}
#endif
