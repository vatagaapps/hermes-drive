import Foundation
let volumes = FileManager.default.mountedVolumeURLs(includingResourceValuesForKeys: [.volumeLocalizedNameKey], options: [.skipHiddenVolumes])!
for url in volumes where url.path.contains("Hermes") {
    print(url.path, try url.resourceValues(forKeys: [.volumeLocalizedNameKey]).volumeLocalizedName ?? "")
}
