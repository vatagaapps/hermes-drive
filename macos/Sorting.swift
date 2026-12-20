import AppKit

extension Client {
    func tableView(_ tableView: NSTableView, sortDescriptorsDidChange oldDescriptors: [NSSortDescriptor]) {
        guard browsing, let order = tableView.sortDescriptors.first else { return }
        fileOrder = order
        let selected = Set(selection.map { $0.text("Name") })
        sortFiles()
        // A draft is outside the server listing. Keep its editor alive until
        // confirmation or cancellation, when filter() rebuilds the table.
        guard folderEditor == nil else { return }
        filter()
        tableView.selectRowIndexes(IndexSet(rows.indices.filter { selected.contains(rows[$0].text("Name")) }),
                                   byExtendingSelection: false)
    }

    func sortFiles() {
        let key = fileOrder.key
        let ascending = fileOrder.ascending
        files.sort { a, b in
            if a.flag("IsDir") != b.flag("IsDir") { return a.flag("IsDir") }
            var result = ComparisonResult.orderedSame
            if key == "Size", !a.flag("IsDir") {
                let left = (a["Size"] as? NSNumber)?.int64Value ?? 0
                let right = (b["Size"] as? NSNumber)?.int64Value ?? 0
                if left != right { return ascending ? left < right : left > right }
            } else if key == "Modified" {
                let left = a["ModifiedAt"] as? NSNumber
                let right = b["ModifiedAt"] as? NSNumber
                if let left, let right {
                    result = left.compare(right)
                } else if left != nil || right != nil {
                    return left != nil
                }
            }
            if result == .orderedSame {
                result = a.text("Name").localizedStandardCompare(b.text("Name"))
            }
            return result == (ascending ? .orderedAscending : .orderedDescending)
        }
    }
}
