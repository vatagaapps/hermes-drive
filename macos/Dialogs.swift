import AppKit

final class Choice:NSPopUpButton {
    var change:(()->Void)?
    init(_ items:[String],_ index:Int = 0) {
        super.init(frame:.zero,pullsDown:false)
        addItems(withTitles:items)
        if items.indices.contains(index) { selectItem(at:index) }
        target = self
        action = #selector(changed)
    }
    required init?(coder:NSCoder) { fatalError() }
    @objc func changed() { change?() }
}

final class FileButton:NSButton {
    weak var field:NSTextField?
    var folder = false
    @objc func choose() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = folder
        panel.canChooseFiles = !folder
        panel.canCreateDirectories = folder
        if !folder { panel.directoryURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".ssh") }
        if panel.runModal() == .OK { field?.stringValue = panel.url?.path ?? "" }
    }
}

extension Client {
    func form(_ title:String,_ fields:[(String,NSView)],_ button:String)->Bool {
        let alert = NSAlert()
        alert.messageText = t(title)
        let grid = NSGridView(views:fields.map { [NSTextField(labelWithString:t($0.0)), $0.1] })
        grid.columnSpacing = 12
        grid.rowSpacing = 10
        grid.column(at:0).xPlacement = .trailing
        grid.column(at:1).width = 350
        grid.column(at:1).xPlacement = .fill
        grid.yPlacement = .center
        grid.frame.size = grid.fittingSize
        alert.accessoryView = grid
        alert.addButton(withTitle:t(button))
        alert.addButton(withTitle:t("Cancel"))
        alert.window.initialFirstResponder = fields.first?.1
        return alert.runModal() == .alertFirstButtonReturn
    }
    func ask(_ title:String,_ label:String,_ initial:String = "", secret:Bool = false)->String? {
        let field = secret ? NSSecureTextField() : NSTextField()
        field.stringValue = initial
        guard form(title,[(label,field)], secret ? "Connect" : "Save") else { return nil }
        return secret ? field.stringValue : field.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
    }
    func settings() {
        let languages = state["languages"] as? [String:String] ?? [:]
        let codes = languages.keys.sorted()
        let picker = Choice(codes.map { languages[$0]! },codes.firstIndex(of:language) ?? 0)
        func check(_ label:String,_ key:String)->NSButton {
            let button = NSButton(checkboxWithTitle:t(label),target:nil,action:nil)
            button.cell?.wraps = true
            button.state = state.flag(key) ? .on : .off
            return button
        }
        let login = check("Open Hermes Drive when I log in to macOS","login")
        let auto = check("Mount the default server","auto")
        let favorites = check("Mount favorite volumes","favorites")
        guard !codes.isEmpty, form("Hermes Drive Settings",[("Language",picker),("On startup",login),("",auto),("",favorites)],"Save") else { return }
        call("settings",["language":codes[picker.indexOfSelectedItem],"login":login.state == .on,"auto":auto.state == .on,"favorites":favorites.state == .on]) { [self] _ in
            if browsing { layoutPage(); filter() } else { showServers() }
        }
    }
    func add() {
        let choice = Choice(["Hermes Cloud","SSH"])
        guard form("Add…",[("Protocol",choice)],"Connect") else { return }
        if choice.indexOfSelectedItem == 1 { edit([:]); return }
        call("agents",[:],"Continue in your browser…") { [self] r in
            show()
            let agents = r.rows("agents")
            guard !agents.isEmpty else { warn(t("Could not load agents")); return }
            let picker = Choice(agents.map { $0.text("name") })
            let host = NSTextField()
            host.placeholderString = "… .agents.nousresearch.com"
            picker.change = { [weak picker] in
                guard let picker else { return }
                host.stringValue = agents[picker.indexOfSelectedItem].text("host")
                host.isEditable = host.stringValue.isEmpty
            }
            picker.changed()
            guard form("Hermes Cloud",[("Server",picker),("Hostname or IP address",host)],"Open files") else { return }
            let profile:Object = ["cloud":true,"host":host.stringValue,"name":agents[picker.indexOfSelectedItem].text("name")]
            connect(["profile":profile])
        }
    }
    func edit(_ profile:Object) {
        let id = profile.text("id")
        if profile.flag("cloud") {
            if let value = ask("Edit…","Name",name(profile)), !value.isEmpty {
                call("rename",["id":id,"name":value]) { _ in self.showServers(id) }
            }
            return
        }
        func field(_ key:String,_ initial:String = "")->NSTextField {
            let f = NSTextField(string:profile[key] as? String ?? initial)
            f.lineBreakMode = .byTruncatingMiddle
            return f
        }
        func path(_ field:NSTextField,_ folder:Bool)->NSStackView {
            let button = FileButton()
            button.title = t("Choose…")
            button.bezelStyle = .rounded
            button.field = field
            button.folder = folder
            button.target = button
            button.action = #selector(FileButton.choose)
            field.setContentCompressionResistancePriority(.defaultLow,for:.horizontal)
            field.setContentHuggingPriority(.defaultLow,for:.horizontal)
            let stack = NSStackView(views:[field,button])
            stack.distribution = .fill
            stack.setHuggingPriority(.defaultLow,for:.horizontal)
            return stack
        }
        let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Hermes Drive").path
        var local = base, number = 1
        while servers.contains(where:{$0.text("target") == local}) { number += 1; local = base + " \(number)" }
        let label = field("name"), host = field("host"), port = field("port","22"), user = field("user")
        let key = field("key"), root = field("root","."), target = field("target",local)
        let auth = Choice(["Password","Private key file","SSH agent"].map(t),profile["mode"] as? Int ?? 2)
        let keyView = path(key,false)
        auth.change = { [weak auth] in
            for case let control as NSControl in keyView.arrangedSubviews { control.isEnabled = auth?.indexOfSelectedItem == 1 }
        }
        auth.changed()
        let fields:[(String,NSView)] = [("Name",label),("Server",host),("Port",port),("Username",user),("Authentication",auth),("Private key",keyView),("Remote folder",root),("Local drive",path(target,true))]
        guard form("Connect via SSH",fields,"Save and connect") else { return }
        let p:Object = ["name":label.stringValue,"host":host.stringValue,"port":port.stringValue,"user":user.stringValue,"mode":auth.indexOfSelectedItem,"key":key.stringValue,"root":root.stringValue,"target":target.stringValue]
        connect(["id":id,"profile":p])
    }
    func nextMount() {
        if !busy && !startup.isEmpty { mount(startup.removeFirst()) }
    }
    func mount(_ key:String) {
        if !state.flag("fuse") {
            startup.removeAll()
            if confirm(t("FUSE-T is required to mount a drive in Finder. "),"FUSE-T website ↗") {
                NSWorkspace.shared.open(URL(string:"https://www.fuse-t.org/")!)
            }
            call("state") { _ in if !self.browsing { self.showServers(key) } }
            return
        }
        connect(["id":key],mounting:true)
    }
    func connect(_ request:Object,mounting:Bool = false) {
        call(mounting ? "mount" : "connect",request,mounting ? "Mounting…" : "Connecting…") { [self] r in
            var args = request
            if let question = r["question"] as? String {
                guard confirm(question,"Server key") else { nextMount(); return }
                args["trust"] = r["trust"]
                connect(args,mounting:mounting)
            } else if let prompt = r["prompt"] as? String {
                guard let secret = ask("Connect",prompt,secret:true) else { nextMount(); return }
                args["password"] = secret
                connect(args,mounting:mounting)
            } else if mounting {
                if !browsing { showServers(request.text("id")) }
                nextMount()
            } else {
                show()
                layoutPage()
                display(r,path:[])
            }
        }
    }
    func download() {
        let chosen = selectedFiles
        guard !chosen.isEmpty else { return }
        var entries = [[String:String]]()
        if chosen.count == 1 {
            let panel = NSSavePanel()
            panel.nameFieldStringValue = chosen[0].text("Name")
            guard panel.runModal() == .OK, let url = panel.url else { return }
            entries.append(["name":chosen[0].text("Name"),"local":url.path])
        } else {
            let panel = NSOpenPanel()
            panel.canChooseDirectories = true
            panel.canChooseFiles = false
            panel.canCreateDirectories = true
            guard panel.runModal() == .OK, let url = panel.url else { return }
            for row in chosen {
                let n = row.text("Name")
                entries.append(["name":n,"local":url.appendingPathComponent(n).path])
            }
        }
        call("download",["parts":parts,"entries":entries],"Downloading…") { _ in }
    }
    func upload() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        guard panel.runModal() == .OK else { return }
        let entries = panel.urls.map { ["name":$0.lastPathComponent,"local":$0.path] }
        call("upload",["parts":parts,"entries":entries],"Uploading…") { _ in self.load(self.parts) }
    }
    func deleteSelection() {
        if !browsing {
            guard let p = server, confirm(name(p)+"\n"+t("Only the local profile will be deleted."),"Delete server?",danger:true) else { return }
            call("remove",["id":p.text("id")]) { _ in self.showServers() }
            return
        }
        let folders = selectedFiles.isEmpty
        let names = (folders ? selection : selectedFiles).map { $0.text("Name") }
        let warning = folders ? t("Permanently delete the selected folders and all their contents?") :
            (names.count == 1 ? t("Permanently delete this file?") : t("Permanently delete {} files?").replacingOccurrences(of:"{}",with:String(names.count)))
        let sample = names.prefix(6).joined(separator:"\n") + (names.count > 6 ? "\n…" : "")
        guard !names.isEmpty, confirm(warning+"\n\n"+sample,"Delete",danger:true) else { return }
        call(folders ? "rmdir" : "delete",["parts":parts,"entries":names.map { ["name":$0] }],"Deleting…") { _ in self.load(self.parts) }
    }
}
