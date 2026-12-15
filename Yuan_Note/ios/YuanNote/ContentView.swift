import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @State private var showSettings = false
    @State private var isLoading = true
    @State private var errorMessage: String?

    var body: some View {
        NavigationStack {
            ZStack {
                Color(
                    red: 0.957,
                    green: 0.941,
                    blue: 0.906
                )
                .ignoresSafeArea()

                if let url = model.robotURL {
                    WebView(
                        url: url,
                        pairingCode: model.pairingCode,
                        reloadNonce: model.reloadNonce,
                        isLoading: $isLoading,
                        errorMessage: $errorMessage
                    )
                    .id(model.sessionInstanceID)
                    .opacity(errorMessage == nil ? 1 : 0.12)
                    .allowsHitTesting(errorMessage == nil)

                    if isLoading && errorMessage == nil {
                        loadingBadge
                    }

                    if let errorMessage {
                        connectionError(message: errorMessage, url: url)
                    }
                } else {
                    invalidURLCard
                }
            }
            .navigationTitle("Yuan_Note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarBackground(Color.white.opacity(0.86), for: .navigationBar)
            .toolbar {
                ToolbarItemGroup(placement: .topBarTrailing) {
                    Button(action: reload) {
                        Image(systemName: "arrow.clockwise")
                    }
                    .accessibilityLabel("刷新")

                    Button {
                        showSettings = true
                    } label: {
                        Label("设置", systemImage: "gearshape")
                    }
                    .accessibilityLabel("机器人直连设置")
                }
            }
            .sheet(isPresented: $showSettings) {
                ConnectionSettingsView()
                    .environmentObject(model)
            }
            .onChange(of: model.reloadNonce) { _, _ in
                errorMessage = nil
                isLoading = true
            }
        }
    }

    private var loadingBadge: some View {
        VStack(spacing: 10) {
            ProgressView()
                .controlSize(.large)
                .tint(Color(red: 0.12, green: 0.35, blue: 0.29))
            Text("正在连接机器人本地服务…")
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(Color(red: 0.12, green: 0.35, blue: 0.29))
        }
        .padding(.horizontal, 24)
        .padding(.vertical, 20)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .shadow(color: .black.opacity(0.09), radius: 20, y: 8)
    }

    private func connectionError(message: String, url: URL) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 10) {
                Image(systemName: "wifi.exclamationmark")
                    .font(.title2.weight(.semibold))
                    .foregroundStyle(Color(red: 0.65, green: 0.26, blue: 0.20))
                Text("无法连接机器人本地服务")
                    .font(.title3.weight(.bold))
            }

            Text(message)
                .font(.body)
                .foregroundStyle(.primary)

            VStack(alignment: .leading, spacing: 5) {
                Text("请检查")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(.secondary)
                Text("1. iPad 与机器人连接同一个 Wi-Fi")
                Text("2. 机器人已启动 Yuan_Note v0.2.0 或更高版本")
                Text("3. 右上角设置中的机器人 IP、端口 8787 和配对码")
            }
            .font(.footnote)
            .foregroundStyle(.secondary)

            Text("当前地址：\(url.absoluteString)")
                .font(.caption.monospaced())
                .foregroundStyle(.secondary)
                .textSelection(.enabled)

            HStack(spacing: 10) {
                Button(action: reload) {
                    Label("重试", systemImage: "arrow.clockwise")
                }
                .buttonStyle(.borderedProminent)
                .tint(Color(red: 0.12, green: 0.35, blue: 0.29))

                Button {
                    showSettings = true
                } label: {
                    Label("机器人设置", systemImage: "gearshape")
                }
                .buttonStyle(.bordered)
            }
        }
        .padding(22)
        .frame(maxWidth: 560)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 24, style: .continuous)
                .stroke(Color.black.opacity(0.06), lineWidth: 1)
        )
        .padding(24)
        .shadow(color: .black.opacity(0.12), radius: 28, y: 12)
    }

    private var invalidURLCard: some View {
        VStack(spacing: 14) {
            Image(systemName: "link.badge.plus")
                .font(.system(size: 34, weight: .semibold))
                .foregroundStyle(Color(red: 0.12, green: 0.35, blue: 0.29))
            Text("机器人地址无效")
                .font(.title3.weight(.bold))
            Text(model.robotURLString)
                .font(.caption.monospaced())
                .foregroundStyle(.secondary)
            Button("机器人设置") {
                showSettings = true
            }
            .buttonStyle(.borderedProminent)
            .tint(Color(red: 0.12, green: 0.35, blue: 0.29))
        }
        .padding(26)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .padding(24)
    }

    private func reload() {
        errorMessage = nil
        isLoading = true
        model.reload()
    }
}

private enum SettingsViewState: Equatable {
    case idle
    case working(String)
    case success(String)
    case warning(String)
    case failure(String)

    var isWorking: Bool {
        if case .working = self { return true }
        return false
    }
}

struct ConnectionSettingsView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss

    @State private var robotDraft = ""
    @State private var pairingDraft = ""
    @State private var llmBaseDraft = ""
    @State private var llmModelDraft = ""
    @State private var apiKeyDraft = ""
    @State private var llmEnabled = true
    @State private var remoteHasAPIKey = false
    @State private var remoteRobotName = ""
    @State private var remoteRobotVersion = ""
    @State private var operationState: SettingsViewState = .idle

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField(
                        "http://192.168.1.50:8787",
                        text: $robotDraft
                    )
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .keyboardType(.URL)
                    .onChange(of: robotDraft) { _, _ in
                        fieldDidChange()
                    }

                    SecureField(
                        "配对码（默认 246810）",
                        text: $pairingDraft
                    )
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .onChange(of: pairingDraft) { _, _ in
                        fieldDidChange()
                    }

                    if !remoteRobotName.isEmpty {
                        Label(
                            "已连接：\(remoteRobotName) · v\(remoteRobotVersion)",
                            systemImage: "checkmark.circle.fill"
                        )
                        .foregroundStyle(Color(red: 0.12, green: 0.35, blue: 0.29))
                    }
                } header: {
                    Text("机器人直连")
                } footer: {
                    Text("机器人运行 Yuan_Note v0.2.0 后会在 8787 端口启动本地服务。iPad 与机器人连接同一个 Wi-Fi 即可，不需要电脑端。")
                }

                Section {
                    Toggle("启用大模型", isOn: $llmEnabled.animation())
                        .onChange(of: llmEnabled) { _, _ in
                            fieldDidChange()
                        }

                    if llmEnabled {
                        TextField(
                            "https://api.openai.com/v1",
                            text: $llmBaseDraft
                        )
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                        .onChange(of: llmBaseDraft) { _, _ in
                            fieldDidChange()
                        }

                        TextField(
                            "模型名称，例如 gpt-4.1-mini",
                            text: $llmModelDraft
                        )
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .onChange(of: llmModelDraft) { _, _ in
                            fieldDidChange()
                        }

                        SecureField(
                            remoteHasAPIKey ? "API Key 已保存，留空保持不变" : "API Key",
                            text: $apiKeyDraft
                        )
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .onChange(of: apiKeyDraft) { _, _ in
                            fieldDidChange()
                        }

                        if remoteHasAPIKey && apiKeyDraft.isEmpty {
                            Label(
                                "机器人已保存 API Key",
                                systemImage: "checkmark.shield.fill"
                            )
                            .foregroundStyle(Color(red: 0.12, green: 0.35, blue: 0.29))
                        }
                    } else {
                        Text("关闭大模型后，机器人使用本地时间解析和规则会议摘要。")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                } header: {
                    Text("大模型配置")
                } footer: {
                    Text("API Key 只保存在 iPad Keychain，并在保存时发送给已配对机器人；不会写入 UserDefaults。留空表示保持机器人已有 Key。")
                }

                operationSection

                Section {
                    Button {
                        saveAndTest()
                    } label: {
                        HStack {
                            Label(
                                "保存并测试",
                                systemImage: "checkmark.shield"
                            )
                            Spacer()
                            if operationState.isWorking {
                                ProgressView()
                            }
                        }
                    }
                    .disabled(operationState.isWorking)
                }

                Section("运行说明") {
                    Text("1. 在机器人上启动 Yuan_Note Skill（v0.2.0 或更高版本）。")
                    Text("2. 填入机器人 Wi-Fi IP、端口 8787 和配对码。")
                    Text("3. 点击“保存并测试”，配对成功后配置会直接发给机器人。")
                    Text("4. 机器人独立完成 ASR、SQLite 存储、到点提醒和大模型调用，即使 iPad 锁屏也能工作。")
                    Text("5. 当前通过可信局域网 HTTP 发送配置，请勿在公共 Wi-Fi 使用。")
                }
                .font(.footnote)
            }
            .navigationTitle("Yuan_Note 机器人直连")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("关闭") {
                        dismiss()
                    }
                }
            }
            .onAppear {
                robotDraft = model.robotURLString
                pairingDraft = model.pairingCode
                llmBaseDraft = model.llmBaseURL
                llmModelDraft = model.llmModel
                llmEnabled = !model.llmBaseURL.isEmpty && !model.llmModel.isEmpty
                remoteHasAPIKey = model.hasStoredAPIKey
                Task {
                    await loadCurrentRobotSettings()
                }
            }
        }
    }

    @ViewBuilder
    private var operationSection: some View {
        switch operationState {
        case .idle:
            EmptyView()
        case .working(let message):
            Section {
                Label {
                    Text(message)
                } icon: {
                    ProgressView()
                }
                .foregroundStyle(.secondary)
            }
        case .success(let message):
            Section {
                Label(message, systemImage: "checkmark.circle.fill")
                    .foregroundStyle(Color(red: 0.12, green: 0.35, blue: 0.29))
            }
        case .warning(let message):
            Section {
                Label(message, systemImage: "exclamationmark.triangle.fill")
                    .foregroundStyle(Color(red: 0.70, green: 0.42, blue: 0.10))
                    .textSelection(.enabled)
            }
        case .failure(let message):
            Section {
                Label(message, systemImage: "xmark.octagon.fill")
                    .foregroundStyle(Color(red: 0.65, green: 0.26, blue: 0.20))
                    .textSelection(.enabled)
            }
        }
    }

    private func fieldDidChange() {
        if !operationState.isWorking {
            operationState = .idle
        }
    }

    private func loadCurrentRobotSettings() async {
        guard !robotDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              !pairingDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return
        }
        do {
            let response = try await model.fetchRobotSettings(
                robotInput: robotDraft,
                pairingInput: pairingDraft
            )
            remoteRobotName = response.robotName
            remoteRobotVersion = response.version
            remoteHasAPIKey = response.llm.hasApiKey
            if !response.llm.baseUrl.isEmpty && !response.llm.model.isEmpty {
                llmBaseDraft = response.llm.baseUrl
                llmModelDraft = response.llm.model
                llmEnabled = true
            } else if llmBaseDraft.isEmpty && llmModelDraft.isEmpty {
                llmEnabled = false
            }
        } catch {
            remoteRobotName = ""
            remoteRobotVersion = ""
        }
    }

    private func saveAndTest() {
        operationState = .working("正在验证配对并保存到机器人…")
        let submittedKey = apiKeyDraft.trimmingCharacters(in: .whitespacesAndNewlines)
        Task {
            let outcome = await model.saveAndTest(
                robotInput: robotDraft,
                pairingInput: pairingDraft,
                llmBaseInput: llmBaseDraft,
                llmModelInput: llmModelDraft,
                apiKeyInput: apiKeyDraft,
                llmEnabled: llmEnabled
            )
            switch outcome {
            case .success(let message):
                operationState = .success(message)
                if !submittedKey.isEmpty {
                    remoteHasAPIKey = true
                }
                apiKeyDraft = ""
                remoteRobotName = remoteRobotName.isEmpty ? "已配对机器人" : remoteRobotName
                remoteRobotVersion = remoteRobotVersion.isEmpty ? "0.2.0" : remoteRobotVersion
            case .savedTestFailed(let message):
                operationState = .warning(message)
                if !submittedKey.isEmpty {
                    remoteHasAPIKey = true
                }
                apiKeyDraft = ""
            case .failure(let message):
                operationState = .failure(message)
            }
        }
    }
}
