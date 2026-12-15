import SwiftUI
import WebKit

struct WebView: UIViewRepresentable {
    let url: URL
    let pairingCode: String
    let reloadNonce: Int
    @Binding var isLoading: Bool
    @Binding var errorMessage: String?

    func makeCoordinator() -> Coordinator {
        Coordinator(self)
    }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.defaultWebpagePreferences.allowsContentJavaScript = true
        configuration.websiteDataStore = .default()
        configuration.applicationNameForUserAgent = "YuanNoteApp/0.2.0"
        if !pairingCode.isEmpty {
            let encoded = (try? JSONSerialization.data(withJSONObject: [pairingCode]))
                .flatMap { String(data: $0, encoding: .utf8) } ?? "[\"\"]"
            let source = """
            try {
              sessionStorage.setItem('yuan_note_token', \(encoded)[0]);
            } catch (error) {}
            """
            configuration.userContentController.addUserScript(
                WKUserScript(
                    source: source,
                    injectionTime: .atDocumentStart,
                    forMainFrameOnly: true
                )
            )
        }

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        webView.allowsLinkPreview = false
        webView.scrollView.keyboardDismissMode = .interactive
        webView.scrollView.contentInsetAdjustmentBehavior = .automatic
        webView.isOpaque = false
        webView.backgroundColor = UIColor(
            red: 0.957,
            green: 0.941,
            blue: 0.906,
            alpha: 1
        )
        context.coordinator.loadIfNeeded(in: webView)
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.parent = self
        context.coordinator.loadIfNeeded(in: webView)
    }

    final class Coordinator: NSObject, WKNavigationDelegate {
        var parent: WebView
        private var lastLoadKey: String?

        init(_ parent: WebView) {
            self.parent = parent
        }

        func loadIfNeeded(in webView: WKWebView) {
            let loadKey = "\(parent.url.absoluteString)#\(parent.reloadNonce)#\(parent.pairingCode.hashValue)"
            guard loadKey != lastLoadKey else { return }
            lastLoadKey = loadKey
            dispatchState {
                self.parent.isLoading = true
                self.parent.errorMessage = nil
            }
            let request = URLRequest(
                url: parent.url,
                cachePolicy: .reloadIgnoringLocalCacheData,
                timeoutInterval: 15
            )
            webView.load(request)
        }

        private func dispatchState(_ block: @escaping () -> Void) {
            DispatchQueue.main.async(execute: block)
        }

        private func friendlyMessage(for error: Error, url: URL) -> String {
            let nsError = error as NSError
            if nsError.domain == NSURLErrorDomain {
                switch nsError.code {
                case NSURLErrorCannotConnectToHost:
                    return "无法连接机器人上的 Yuan_Note 本地服务（\(url.host ?? "未知地址")）。请确认机器人 Skill 已启动。"
                case NSURLErrorCannotFindHost:
                    return "找不到机器人地址 \(url.host ?? "")，请检查机器人 IP。"
                case NSURLErrorNotConnectedToInternet:
                    return "iPad 没有连接到 Wi-Fi，请连接与机器人相同的网络。"
                case NSURLErrorTimedOut:
                    return "连接机器人本地服务超时，请检查机器人和 Wi-Fi 网络。"
                case NSURLErrorNetworkConnectionLost:
                    return "网络连接中断，请点击重试。"
                case NSURLErrorAppTransportSecurityRequiresSecureConnection:
                    return "系统阻止了明文 HTTP 连接，请检查 App 的网络配置。"
                default:
                    break
                }
            }
            return "页面加载失败：\(error.localizedDescription)"
        }

        func webView(
            _ webView: WKWebView,
            decidePolicyFor navigationAction: WKNavigationAction,
            decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
        ) {
            guard let target = navigationAction.request.url else {
                decisionHandler(.allow)
                return
            }
            if target.scheme == "about" || target.scheme == "data" {
                decisionHandler(.allow)
                return
            }
            let sameHost = target.host == parent.url.host
            let samePort = target.port == parent.url.port
            if sameHost && samePort {
                decisionHandler(.allow)
                return
            }
            if navigationAction.navigationType == .linkActivated {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.cancel)
        }

        func webView(
            _ webView: WKWebView,
            didStartProvisionalNavigation navigation: WKNavigation?
        ) {
            dispatchState {
                self.parent.isLoading = true
                self.parent.errorMessage = nil
            }
        }

        func webView(
            _ webView: WKWebView,
            didFinish navigation: WKNavigation?
        ) {
            dispatchState {
                self.parent.isLoading = false
                self.parent.errorMessage = nil
            }
        }

        func webView(
            _ webView: WKWebView,
            didFailProvisionalNavigation navigation: WKNavigation?,
            withError error: Error
        ) {
            let nsError = error as NSError
            if nsError.domain == NSURLErrorDomain && nsError.code == NSURLErrorCancelled {
                return
            }
            let message = friendlyMessage(for: error, url: parent.url)
            dispatchState {
                self.parent.isLoading = false
                self.parent.errorMessage = message
            }
        }

        func webView(
            _ webView: WKWebView,
            didFail navigation: WKNavigation?,
            withError error: Error
        ) {
            let message = friendlyMessage(for: error, url: parent.url)
            dispatchState {
                self.parent.isLoading = false
                self.parent.errorMessage = message
            }
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            webView.reload()
        }
    }
}
