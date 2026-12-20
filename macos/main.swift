import AppKit
import UniformTypeIdentifiers

typealias Object = [String:Any]
extension Dictionary where Key == String, Value == Any {
    func text(_ key:String) -> String { self[key] as? String ?? "" }
    func flag(_ key:String) -> Bool { self[key] as? Bool ?? false }
    func rows(_ key:String) -> [Object] { self[key] as? [Object] ?? [] }
}
let resources = Bundle.main.resourceURL!
let coreURL = resources.appendingPathComponent("Core/DriveCore")

final class Bridge {
    let process = Process(), input = Pipe(), output = Pipe()
    let queue = DispatchQueue(label:"app.hermesdrive.core")
    func start() throws {
        process.executableURL = coreURL
        process.standardInput = input
        process.standardOutput = output
        try process.run()
    }
    func request(_ message:Object, _ completion:@escaping (Object)->Void) {
        queue.async { [self] in
            let result:Object
            do {
                var data = try JSONSerialization.data(withJSONObject:message)
                data.append(10)
                try input.fileHandleForWriting.write(contentsOf:data)
                var reply = Data()
                repeat {
                    let chunk = output.fileHandleForReading.availableData
                    if chunk.isEmpty { throw CocoaError(.fileReadUnknown) }
                    reply.append(chunk)
                } while reply.last != 10
                result = try JSONSerialization.jsonObject(with:reply) as? Object ?? ["error":"DriveCore"]
            } catch { result = ["error":error.localizedDescription] }
            DispatchQueue.main.async { completion(result) }
        }
    }
}

class FileTable:NSTableView {
    var context:(()->NSMenu)?
    override func menu(for event:NSEvent) -> NSMenu? {
        let index = row(at:convert(event.locationInWindow, from:nil))
        if index < 0 { deselectAll(nil) }
        else if !selectedRowIndexes.contains(index) { selectRowIndexes([index], byExtendingSelection:false) }
        return context?()
    }
}

class Client:NSObject, NSApplicationDelegate, NSWindowDelegate, NSTableViewDataSource, NSTableViewDelegate, NSSearchFieldDelegate, NSToolbarDelegate, NSMenuItemValidation {
    let core = Bridge()
    let window = NSWindow(contentRect:NSRect(x:0,y:0,width:900,height:520),
                          styleMask:[.titled,.closable,.miniaturizable,.resizable,.fullSizeContentView],
                          backing:.buffered, defer:false)
    let table = FileTable(), search = NSSearchField(), status = NSTextField(labelWithString:"")
    let spinner = NSProgressIndicator()
    lazy var tray = NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
    var strings = [String:String](), language = "", state = Object()
    var servers = [Object](), files = [Object](), rows = [Object]()
    var history = [[String]](), position = -1
    var parts:[String] { position < 0 ? [] : history[position] }
    var busy = false, startup = [String]()
    var current:Object? { servers.first { $0.text("id") == state.text("current") } }
    var browsing:Bool { current != nil }
    var selection:[Object] { table.selectedRowIndexes.compactMap { rows.indices.contains($0) ? rows[$0] : nil } }
    var server:Object? { browsing ? current : selection.first }
    var selectedFiles:[Object] { selection.filter { !$0.flag("IsDir") } }
    var actions = [String:NSToolbarItem]()
    var toolbarIDs = [NSToolbarItem.Identifier]()
    var normalStatus = ""
    func t(_ key:String) -> String { strings[key] ?? key }
    func symbol(_ name:String) -> NSImage? { NSImage(systemSymbolName:name,accessibilityDescription:nil) }
    func name(_ p:Object) -> String { p.text("name").isEmpty ? p.text("host") : p.text("name") }

    func applicationDidFinishLaunching(_ notification:Notification) {
        do { try core.start() } catch { warn(error.localizedDescription); NSApp.terminate(nil); return }
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width:690,height:360)
        window.toolbarStyle = .unified
        window.center()
        window.setFrameAutosaveName("HermesNativeWindow")
        let scroll = NSScrollView()
        scroll.documentView = table
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        table.style = .inset
        table.usesAlternatingRowBackgroundColors = true
        table.rowSizeStyle = .medium
        table.delegate = self
        table.dataSource = self
        table.target = self
        table.doubleAction = #selector(activateRow)
        table.context = { [weak self] in self?.contextMenu() ?? NSMenu() }
        search.delegate = self
        search.frame.size = NSSize(width:160,height:24)
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        status.font = .systemFont(ofSize:12)
        status.textColor = .secondaryLabelColor
        status.lineBreakMode = .byTruncatingMiddle
        let content = window.contentView!
        for view in [scroll,spinner,status] as [NSView] {
            view.translatesAutoresizingMaskIntoConstraints = false
            content.addSubview(view)
        }
        let guide = content.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            scroll.topAnchor.constraint(equalTo:guide.topAnchor),
            scroll.leadingAnchor.constraint(equalTo:content.leadingAnchor),
            scroll.trailingAnchor.constraint(equalTo:content.trailingAnchor),
            scroll.bottomAnchor.constraint(equalTo:content.bottomAnchor,constant:-32),
            status.leadingAnchor.constraint(equalTo:content.leadingAnchor,constant:16),
            status.trailingAnchor.constraint(equalTo:content.trailingAnchor,constant:-38),
            status.bottomAnchor.constraint(equalTo:content.bottomAnchor,constant:-8),
            spinner.centerYAnchor.constraint(equalTo:status.centerYAnchor),
            spinner.trailingAnchor.constraint(equalTo:content.trailingAnchor,constant:-12)
        ])
        let mark = NSImage(size: NSSize(width:20, height:20), flipped:true) { _ in
            NSColor.black.setFill()
            for x:CGFloat in [3,14] {
                NSBezierPath(roundedRect:NSRect(x:x,y:1,width:3,height:12),xRadius:1,yRadius:1).fill()
            }
            NSBezierPath(rect:NSRect(x:5,y:5.5,width:10,height:3)).fill()
            NSBezierPath(roundedRect:NSRect(x:2,y:15,width:16,height:3),xRadius:1.5,yRadius:1.5).fill()
            return true
        }
        mark.isTemplate = true
        tray.button?.image = mark
        tray.button?.toolTip = "Hermes Drive"
        tray.button?.setAccessibilityLabel("Hermes Drive")
        tray.isVisible = true
        show()
        Timer.scheduledTimer(timeInterval:3,target:self,selector:#selector(checkVolumes),userInfo:nil,repeats:true)
        call("state") { r in
            self.showServers()
            self.startup = r["startup"] as? [String] ?? []
            self.nextMount()
        }
    }
    @objc func checkVolumes() {
        guard !busy, NSApp.modalWindow == nil, servers.contains(where:{$0.flag("mounted")}) else { return }
        let previous = servers.filter { $0.flag("mounted") }.map { $0.text("id") }
        core.request(["op":"state"]) { [self] result in
            let fresh = result.rows("servers")
            guard !busy, result["servers"] != nil,
                  previous != fresh.filter({$0.flag("mounted")}).map({$0.text("id")}) else { return }
            let selected = server?.text("id") ?? ""
            servers = fresh
            if !browsing { showServers(selected) }
            update()
        }
    }
    @objc func reopenWindow(_ notification: Notification) { show() }
    @objc func show() {
        NSApp.setActivationPolicy(.regular)
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
    }
    func windowWillClose(_ notification:Notification) { NSApp.setActivationPolicy(.accessory) }
    func applicationShouldHandleReopen(_ sender:NSApplication, hasVisibleWindows flag:Bool)->Bool { show(); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { false }
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        if busy || servers.contains(where:{$0.flag("mounted")}) {
            show(); warn(t("Finish operations and unmount all drives before quitting")); return .terminateCancel
        }
        try? core.input.fileHandleForWriting.close()
        return .terminateNow
    }
    func call(_ op:String,_ fields:Object = [:],_ message:String = "Connecting…", done:@escaping (Object)->Void) {
        guard !busy else { return }
        busy = true
        spinner.startAnimation(nil)
        table.isEnabled = false
        status.stringValue = t(message)
        update()
        var request = fields
        request["op"] = op
        core.request(request) { [self] r in
            busy = false
            spinner.stopAnimation(nil)
            table.isEnabled = true
            if r["servers"] != nil {
                state = r
                servers = r.rows("servers")
                if language != r.text("language") {
                    language = r.text("language")
                    let url = resources.appendingPathComponent("locales/\(language).json")
                    strings = (try? JSONDecoder().decode([String:String].self,from:Data(contentsOf:url))) ?? [:]
                    menus()
                }
            }
            if !r.text("error").isEmpty {
                warn(r.text("error"))
                nextMount()
            } else {
                if !r.text("warning").isEmpty { warn(r.text("warning")) }
                done(r)
            }
            update()
        }
    }
    func warn(_ message:String) {
        let alert = NSAlert()
        alert.messageText = "Hermes Drive"
        alert.informativeText = message
        alert.runModal()
    }
    func confirm(_ text:String,_ button:String, danger:Bool = false) -> Bool {
        let alert = NSAlert()
        alert.messageText = t(button)
        alert.informativeText = text
        let ok = alert.addButton(withTitle:t(button))
        let cancel = alert.addButton(withTitle:t("Cancel"))
        if danger {
            ok.hasDestructiveAction = true
            ok.keyEquivalent = ""
            cancel.keyEquivalent = "\r"
        }
        return alert.runModal() == .alertFirstButtonReturn
    }
    func menuItem(_ menu:NSMenu,_ title:String,_ id:String,_ key:String = "", shift:Bool = false) {
        let item = menu.addItem(withTitle:t(title),action:#selector(click(_:)),keyEquivalent:key)
        item.target = self
        item.representedObject = id
        if shift { item.keyEquivalentModifierMask = [.command,.shift] }
    }
    func menus() {
        let bar = NSMenu()
        func submenu(_ title:String) -> NSMenu {
            let m = NSMenu(title:t(title))
            bar.addItem(NSMenuItem())
            bar.items.last?.submenu = m
            return m
        }
        let app = submenu("Hermes Drive")
        menuItem(app,"Settings…","settings",",")
        menuItem(app,"Close Window","close","w")
        menuItem(app,"Quit Hermes Drive","quit","q")
        let files = submenu("Files")
        for (title,id,key) in [("Hermes Servers","servers","1"),("Add…","add","n"),("Back","back","["),("Forward","forward","]"),("Refresh","refresh","r"),("Download","download","d"),("Upload…","upload","u"),("Search this folder","search","f"),("Delete","delete","\u{8}")] {
            menuItem(files,title,id,key)
        }
        menuItem(files,"New folder…","mkdir","n",shift:true)
        let edit = submenu("Edit…")
        for (title,sel,key) in [("Cut","cut:","x"),("Copy","copy:","c"),("Paste","paste:","v"),(t("Select all"),"selectAll:","a")] {
            edit.addItem(withTitle:title,action:NSSelectorFromString(sel),keyEquivalent:key)
        }
        NSApp.mainMenu = bar
        let menu = NSMenu()
        menuItem(menu,"Open Hermes Drive","show")
        menuItem(menu,"Hermes Servers","servers")
        menuItem(menu,"Mount favorites","favorites")
        menuItem(menu,"Settings…","settings")
        menuItem(menu,"Quit Hermes Drive","quit")
        tray.menu = menu
    }
    func contextMenu() -> NSMenu {
        let menu = NSMenu()
        let items = browsing ? [("Open folder","open"),("New folder…","mkdir"),("Download","download"),("Upload…","upload"),("Delete","delete"),("Refresh","refresh")] :
            [("Connect","open"),("Add…","add"),("Edit…","edit"),("Favorites","favorite"),("Default","default"),("Mount","mount"),("Unmount","unmount"),("Delete","delete")]
        for (title,id) in items where enabled(id) { menuItem(menu,title,id) }
        if browsing { menu.addItem(withTitle:t("Select all"),action:#selector(NSTableView.selectAll(_:)),keyEquivalent:"").target = table }
        return menu
    }
    func enabled(_ id:String)->Bool {
        if ["show","close","quit"].contains(id) { return true }
        if busy || NSApp.modalWindow != nil { return false }
        let mounted = server?.flag("mounted") == true
        switch id {
        case "back": return position > 0
        case "forward": return position >= 0 && position+1 < history.count
        case "up": return !parts.isEmpty
        case "add": return !browsing
        case "edit": return !browsing && server != nil && !mounted
        case "favorite","default": return !browsing && server != nil
        case "open": return selection.count == 1 && (!browsing || selection[0].flag("IsDir"))
        case "mount": return server != nil && server?.flag("cloud") != true && !mounted
        case "unmount","finder": return mounted
        case "mkdir","upload","refresh","search": return browsing
        case "download": return browsing && !selectedFiles.isEmpty
        case "delete":
            if !browsing { return server != nil && !mounted }
            return !selection.isEmpty && (selectedFiles.isEmpty || current?.flag("cloud") == true)
        default: return true
        }
    }
    func validateMenuItem(_ menuItem:NSMenuItem)->Bool { enabled(menuItem.representedObject as? String ?? "") }
    func layoutPage() {
        window.toolbar = nil
        actions.removeAll()
        toolbarIDs.removeAll()
        func tool(_ id:String,_ title:String,_ image:String) {
            let key = NSToolbarItem.Identifier(id)
            let item = NSToolbarItem(itemIdentifier:key)
            item.label = t(title)
            item.toolTip = t(title)
            item.image = symbol(image)
            item.target = self
            item.action = #selector(click(_:))
            item.autovalidates = false
            actions[id] = item
            toolbarIDs.append(key)
        }
        if browsing {
            tool("servers","Hermes Servers","server.rack")
            tool("back","Back","chevron.left")
            tool("forward","Forward","chevron.right")
            tool("up","Up","arrow.up")
            toolbarIDs.append(.flexibleSpace)
            tool("refresh","Refresh","arrow.clockwise")
            tool("mkdir","New folder…","folder.badge.plus")
            tool("download","Download","arrow.down.to.line")
            tool("upload","Upload…","arrow.up.to.line")
            tool("delete","Delete","trash")
            let item = NSSearchToolbarItem(itemIdentifier:.init("search"))
            item.searchField = search
            search.placeholderString = t("Search this folder")
            item.label = t("Search this folder")
            item.autovalidates = false
            actions["search"] = item
            toolbarIDs.append(item.itemIdentifier)
        } else {
            toolbarIDs.append(.flexibleSpace)
            tool("add","Add…","plus")
            tool("edit","Edit…","pencil")
            tool("delete","Delete","minus")
            tool("favorite","Favorites","star")
            tool("default","Default","checkmark.circle")
        }
        if !browsing || current?.flag("cloud") != true {
            tool("mount","Mount","externaldrive.badge.plus")
            tool("unmount","Unmount","eject")
            tool("finder","Show in Finder","folder")
        }
        if !browsing { tool("open","Connect","arrow.right.circle.fill") }
        tool("settings","Settings…","gearshape")
        let toolbar = NSToolbar(identifier:browsing ? "Files" : "Servers")
        toolbar.displayMode = .iconOnly
        toolbar.delegate = self
        window.toolbar = toolbar
        for col in table.tableColumns { table.removeTableColumn(col) }
        table.allowsMultipleSelection = browsing
        let columns = browsing ? [("Name",360),("Size",110),("Modified",170)] :
            [("Server",300),("Folder",170),("Favorites",100),("Drive",140)]
        for (index,col) in columns.enumerated() {
            let c = NSTableColumn(identifier:.init(col.0))
            c.title = t(col.0)
            c.width = CGFloat(col.1)
            c.resizingMask = index == 0 ? [.autoresizingMask,.userResizingMask] : [.userResizingMask]
            table.addTableColumn(c)
        }
        table.sizeToFit()
    }
    func toolbarDefaultItemIdentifiers(_ toolbar:NSToolbar)->[NSToolbarItem.Identifier] { toolbarIDs }
    func toolbarAllowedItemIdentifiers(_ toolbar:NSToolbar)->[NSToolbarItem.Identifier] { toolbarIDs }
    func toolbar(_ toolbar:NSToolbar,itemForItemIdentifier key:NSToolbarItem.Identifier,willBeInsertedIntoToolbar flag:Bool)->NSToolbarItem? { actions[key.rawValue] }
    func numberOfRows(in tableView:NSTableView)->Int { rows.count }
    func tableViewSelectionDidChange(_ notification:Notification) { update() }
    func update() {
        for (id,item) in actions { item.isEnabled = enabled(id) }
        if !busy {
            status.stringValue = browsing && !selectedFiles.isEmpty ?
                t("Selected files: {}").replacingOccurrences(of:"{}",with:String(selectedFiles.count)) : normalStatus
        }
    }
    func tableView(_ tableView:NSTableView,viewFor col:NSTableColumn?,row:Int)->NSView? {
        guard let col, rows.indices.contains(row) else { return nil }
        let p = rows[row], key = col.identifier.rawValue
        let cell = tableView.makeView(withIdentifier:col.identifier,owner:self) as? NSTableCellView ?? NSTableCellView()
        if cell.textField == nil {
            cell.identifier = col.identifier
            let label = NSTextField(labelWithString:"")
            label.lineBreakMode = .byTruncatingMiddle
            label.translatesAutoresizingMaskIntoConstraints = false
            cell.addSubview(label)
            cell.textField = label
            var leading = cell.leadingAnchor
            if key == "Name" || key == "Server" {
                let icon = NSImageView()
                icon.translatesAutoresizingMaskIntoConstraints = false
                cell.addSubview(icon)
                cell.imageView = icon
                NSLayoutConstraint.activate([icon.widthAnchor.constraint(equalToConstant:20),icon.heightAnchor.constraint(equalToConstant:20),icon.leadingAnchor.constraint(equalTo:leading),icon.centerYAnchor.constraint(equalTo:cell.centerYAnchor)])
                leading = icon.trailingAnchor
            }
            NSLayoutConstraint.activate([label.leadingAnchor.constraint(equalTo:leading,constant:6),label.trailingAnchor.constraint(equalTo:cell.trailingAnchor),label.centerYAnchor.constraint(equalTo:cell.centerYAnchor)])
        }
        let text:String
        switch key {
        case "Name":
            text = p.text("Name")
            cell.imageView?.image = NSWorkspace.shared.icon(for:p.flag("IsDir") ? .folder : (UTType(filenameExtension:(text as NSString).pathExtension) ?? .data))
        case "Size": text = p.flag("IsDir") ? "—" : ByteCountFormatter.string(fromByteCount:(p["Size"] as? NSNumber)?.int64Value ?? 0,countStyle:.file)
        case "Modified": text = String(p.text("ModTime").prefix(16)).replacingOccurrences(of:"T",with:" ")
        case "Server":
            text = name(p) + (p.flag("default") ? "  ·  " + t("Default") : "")
            cell.imageView?.image = symbol(p.flag("cloud") ? "cloud" : "server.rack")
        case "Folder": text = p.text("root")
        case "Favorites": text = p.flag("favorite") ? "★" : "☆"
        default: text = p.flag("cloud") ? "Hermes Cloud" : t(p.flag("mounted") ? "Mounted" : "Unmounted")
        }
        cell.textField?.stringValue = text
        return cell
    }
    func showServers(_ selected:String = "") {
        history = []; position = -1; files = []; search.stringValue = ""
        window.title = t("Hermes Servers")
        rows = servers
        layoutPage()
        table.reloadData()
        if let index = rows.firstIndex(where: { selected.isEmpty ? $0.flag("default") : $0.text("id") == selected }) {
            table.selectRowIndexes([index],byExtendingSelection:false)
        }
        normalStatus = !state.flag("fuse") ? t("FUSE-T is required to mount a drive in Finder. ") + t("You can still browse and transfer files.") :
            t(rows.isEmpty ? "Add your first server." : "Select a server or add a new one.")
        window.makeFirstResponder(table)
        update()
    }
    func filter() {
        rows = files.filter { search.stringValue.isEmpty || $0.text("Name").localizedCaseInsensitiveContains(search.stringValue) }
        table.deselectAll(nil)
        table.reloadData()
        normalStatus = "/" + parts.joined(separator:"/") + "   ·   " + t("Items in folder: {}").replacingOccurrences(of:"{}",with:String(rows.count))
        update()
    }
    func controlTextDidChange(_ notification:Notification) { if browsing { filter() } }
    func display(_ data:Object, path:[String], index:Int? = nil) {
        if let index { position = index }
        else if position == -1 || path != parts {
            history = Array(history.prefix(position+1)) + [path]
            position += 1
        }
        files = data.rows("rows").filter {
            let n = $0.text("Name")
            return !n.isEmpty && ![".",".."].contains(n) && !n.contains("/") && !n.contains("\0")
        }.sorted {
            if $0.flag("IsDir") != $1.flag("IsDir") { return $0.flag("IsDir") }
            return $0.text("Name").localizedStandardCompare($1.text("Name")) == .orderedAscending
        }
        window.title = path.last ?? name(current ?? [:])
        search.stringValue = ""
        filter()
        window.makeFirstResponder(table)
    }
    func load(_ path:[String],index:Int? = nil) {
        call("list",["parts":path],"Loading folder…") { self.display($0,path:path,index:index) }
    }
    @objc func activateRow() {
        guard !busy, selection.count == 1 else { return }
        if !browsing { connect(["id":selection[0].text("id")]); return }
        if selection[0].flag("IsDir") { load(parts + [selection[0].text("Name")]) }
        else { download() }
    }
    @objc func click(_ sender:AnyObject) {
        let id = (sender as? NSToolbarItem)?.itemIdentifier.rawValue ?? ((sender as? NSMenuItem)?.representedObject as? String ?? "")
        guard enabled(id) else { return }
        let key = server?.text("id") ?? ""
        switch id {
        case "show": show()
        case "close": window.performClose(nil)
        case "quit": NSApp.terminate(nil)
        case "servers":
            show()
            if browsing { call("disconnect") { _ in self.showServers(key) } }
        case "open": activateRow()
        case "add": add()
        case "edit": edit(server!)
        case "default","favorite": call(id,["id":key]) { _ in self.showServers(key) }
        case "settings": show(); settings()
        case "back","forward":
            let next = position + (id == "back" ? -1 : 1)
            load(history[next],index:next)
        case "up": load(Array(parts.dropLast()))
        case "refresh": load(parts)
        case "search":
            (actions["search"] as? NSSearchToolbarItem)?.beginSearchInteraction()
            window.makeFirstResponder(search)
        case "finder": NSWorkspace.shared.open(URL(fileURLWithPath:server!.text("target")))
        case "mount": mount(key)
        case "unmount":
            if confirm(t("Have you closed all files and finished writing?"),"Unmount") {
                call("unmount",["id":key],"Unmounting…") { _ in if !self.browsing { self.showServers(key) } }
            }
        case "favorites":
            show()
            startup = servers.filter { $0.flag("favorite") && !$0.flag("cloud") && !$0.flag("mounted") }.map { $0.text("id") }
            nextMount()
        case "download": download()
        case "upload": upload()
        case "mkdir":
            if let value = ask("New folder…","Name") {
                call("mkdir",["parts":parts,"name":value],"Creating folder…") { [self] _ in
                    call("list",["parts":parts],"Loading folder…") { [self] reply in
                        display(reply,path:parts)
                        if let i = rows.firstIndex(where:{$0.text("Name") == value && $0.flag("IsDir")}) {
                            table.selectRowIndexes([i],byExtendingSelection:false)
                            table.scrollRowToVisible(i)
                        }
                    }
                }
            }
        case "delete": deleteSelection()
        default: break
        }
    }
}

do {
    guard try SingleInstance.acquire() else { exit(EXIT_SUCCESS) }
} catch {
    _ = NSApplication.shared
    NSAlert(error: error).runModal()
    exit(EXIT_FAILURE)
}
let application = NSApplication.shared
let client = Client()
application.delegate = client
DistributedNotificationCenter.default().addObserver(client, selector: #selector(Client.reopenWindow(_:)),
                                                     name: SingleInstance.reopen, object: nil,
                                                     suspensionBehavior: .deliverImmediately)
#if SMOKE_TEST
smokeTest(client)
#endif
application.run()
