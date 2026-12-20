import AppKit

extension Client {
    func beginFolder() {
        guard browsing, !busy, folderEditor == nil else { return }
        let base = t("New folder…").trimmingCharacters(in: CharacterSet(charactersIn: "…"))
        let names = Set(files.map { $0.text("Name").lowercased() })
        var name = base
        var suffix = 2
        while names.contains(name.lowercased()) {
            name = "\(base) \(suffix)"
            suffix += 1
        }
        // Only the filtered view contains the draft, never the server listing.
        rows.insert(["Name": name, "IsDir": true], at: 0)
        table.reloadData()
        table.scrollRowToVisible(0)
        table.selectRowIndexes([0], byExtendingSelection: false)
        table.layoutSubtreeIfNeeded()
        guard let cell = table.view(atColumn: 0, row: 0, makeIfNecessary: true) as? NSTableCellView,
              let field = cell.textField else { filter(); return }
        folderEditor = field
        field.isEditable = true
        field.isSelectable = true
        field.delegate = self
        field.focusRingType = .default
        update()
        field.selectText(nil)
    }

    func control(_ control: NSControl, textView: NSTextView, doCommandBy command: Selector) -> Bool {
        guard control === folderEditor else { return false }
        if command == #selector(NSResponder.cancelOperation(_:)) {
            finishFolder(nil)
            return true
        }
        if command == #selector(NSResponder.insertNewline(_:)) {
            finishFolder(textView.string)
            return true
        }
        return false
    }

    func controlTextDidEndEditing(_ notification: Notification) {
        guard let field = notification.object as? NSTextField, field === folderEditor else { return }
        let movement = notification.userInfo?["NSTextMovement"] as? Int
        finishFolder(movement == NSTextMovement.cancel.rawValue ? nil : field.stringValue)
    }

    func finishFolder(_ input: String?) {
        guard let field = folderEditor else { return }
        let value = input?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        if input != nil {
            let invalid = value.isEmpty || value == "." || value == ".." ||
                value.contains("/") || value.contains("\\") || value.contains("\0")
            if invalid || files.contains(where: { $0.text("Name") == value }) {
                status.stringValue = t(invalid ? "Invalid filename" : "A file or folder with this name already exists on the server")
                DispatchQueue.main.async { [weak self] in
                    guard self?.folderEditor === field else { return }
                    if let editor = field.currentEditor() {
                        editor.selectAll(nil)
                    } else {
                        field.selectText(nil)
                    }
                }
                return
            }
        }
        folderEditor = nil
        field.delegate = nil
        field.abortEditing()
        field.isEditable = false
        field.isSelectable = false
        filter()
        window.makeFirstResponder(table)
        guard input != nil else { return }
        let path = parts
        call("mkdir", ["parts": path, "name": value], "Creating folder…") { [self] _ in
            call("list", ["parts": path], "Loading folder…") { [self] reply in
                display(reply, path: path)
                if let i = rows.firstIndex(where: { $0.text("Name") == value && $0.flag("IsDir") }) {
                    table.selectRowIndexes([i], byExtendingSelection: false)
                    table.scrollRowToVisible(i)
                }
            }
        }
    }
}
