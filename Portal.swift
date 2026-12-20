import AppKit
import WebKit

// Only file data crosses the pipe. WebKit owns the entire sign-in session.
let script = """
const url = new URL(location.href);
if (url.protocol !== 'https:' || !(url.hostname === 'nousresearch.com' ||
    url.hostname.endsWith('.nousresearch.com'))) throw Error('origin');
const base = url.pathname.match(/^\\/p\\/[^/]+\\//)?.[0] || '/';
if (expected && expected !== url.origin + base) throw Error('agent');
const endpoint = new URL(base + 'api/files', url.origin);
const options = {redirect:'error', mode:'same-origin', cache:'no-store',
                 signal:AbortSignal.timeout(60000)};
if (op === 'upload') {
    endpoint.pathname += '/upload-stream';
    const form = new FormData();
    form.append('path', path);
    form.append('overwrite', 'false');
    form.append('file', new Blob([Uint8Array.from(atob(data), c=>c.charCodeAt(0))]), 'upload');
    options.method = 'POST';
    options.body = form;
} else {
    if (op === 'download') endpoint.pathname += '/download';
    if (path) endpoint.searchParams.set('path', path);
}
const response = await fetch(endpoint, options);
if (!response.ok) return {error:response.status};
if (op === 'download') {
    if (!/attachment/i.test(response.headers.get('content-disposition') || '')) throw Error('file');
    const blob = await response.blob();
    if (blob.size > 16777216) return {error:413};
    return await new Promise((resolve,reject)=>{
        const reader = new FileReader();
        reader.onload = ()=>resolve({data:reader.result.split(',')[1]});
        reader.onerror = reject;
        reader.readAsDataURL(blob);
    });
}
const result = await response.json();
if (op === 'upload') return {ok:true};
if (!Array.isArray(result.entries) || typeof result.path !== 'string') throw Error('listing');
return {agent:url.origin + base, path:result.path, entries:result.entries};
"""

@MainActor final class Portal: NSObject, WKUIDelegate, WKNavigationDelegate, NSWindowDelegate {
    let window = NSWindow(contentRect: NSRect(x:0,y:0,width:1040,height:740),
                          styleMask:[.titled,.closable,.resizable], backing:.buffered, defer:false)
    let web: WKWebView = { let config = WKWebViewConfiguration(); config.websiteDataStore = .nonPersistent(); return WKWebView(frame:.zero, configuration:config) }()
    let button = NSButton(title: CommandLine.arguments[1], target:nil, action:nil)
    let target = CommandLine.arguments[2]
    var active = false
    var probing = false

    func start() {
        window.delegate = self
        window.isReleasedWhenClosed = false
        web.uiDelegate = self
        web.navigationDelegate = self
        web.allowsBackForwardNavigationGestures = true
        button.target = self
        button.action = #selector(connect)
        let stack = NSStackView(views:[button,web])
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.edgeInsets.top = 8
        window.contentView = stack
        web.widthAnchor.constraint(equalTo:stack.widthAnchor).isActive = true
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        web.load(URLRequest(url:URL(string:target.isEmpty ? "https://portal.nousresearch.com/" : target)!))
        DispatchQueue.global().async {
            while let line = readLine() {
                DispatchQueue.main.async { self.run(line) }
            }
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }

    func windowWillClose(_ notification: Notification) { NSApp.terminate(nil) }
    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        window.title = view.url?.host ?? "Nous Portal"
        guard !active, !probing, let url = view.url, url.scheme == "https",
              let host = url.host, host.hasSuffix(".agents.nousresearch.com"),
              target.isEmpty || target == "https://" + host + "/" else { return }
        probing = true
        button.isEnabled = false
        let args = ["op":"list","expected":"","path":"","data":""]
        web.callAsyncJavaScript(script, arguments:args, in:nil, in:.defaultClient) { result in
            self.probing = false
            self.button.isEnabled = true
            guard self.web.url == url, !self.web.isLoading,
                  let reply = (try? result.get()) as? [String:Any],
                  reply["entries"] != nil else { return }
            self.active = true
            self.send(reply)
        }
    }
    func webView(_ view: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if action.request.url?.scheme == "https" { view.load(action.request) }
        return nil
    }
    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        decisionHandler(!active && action.request.url?.scheme == "https" ? .allow : .cancel)
    }
    @objc func connect() {
        guard target.isEmpty || web.url?.host == URL(string:target)?.host else { return }
        button.isEnabled = false
        active = true
        web.stopLoading()
        run(#"{"op":"list","expected":"","path":"","data":""}"#)
    }
    func run(_ line:String) {
        guard active, let args = try? JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any] else { return }
        web.callAsyncJavaScript(script, arguments:args, in:nil, in:.defaultClient) { result in
            let reply = (try? result.get()) as? [String:Any] ?? ["error":0]
            self.send(reply)
        }
    }
    func send(_ reply: [String:Any]) {
            if self.window.isVisible { self.window.orderOut(nil) }
            let data = (try? JSONSerialization.data(withJSONObject:reply)) ?? Data("{}".utf8)
            FileHandle.standardOutput.write(data + Data([10]))
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let portal = Portal()
portal.start()
app.run()
