import Foundation
import SwiftUI

struct LLMSettingsSnapshot: Decodable, Equatable {
    let baseUrl: String
    let model: String
    let hasApiKey: Bool
    let updatedAt: String?
}

struct RobotSettingsResponse: Decodable {
    let ok: Bool
    let robotName: String
    let version: String
    let timezone: String
    let authEnabled: Bool
    let llm: LLMSettingsSnapshot
}

struct LLMTestResult: Decodable {
    let ok: Bool
    let model: String
    let latencyMs: Int
    let reply: String
}

struct LLMTestResponse: Decodable {
    let ok: Bool
    let result: LLMTestResult
}

enum SettingsSaveOutcome: Equatable {
    case success(String)
    case savedTestFailed(String)
    case failure(String)
}

private struct APIErrorBody: Decodable {
    let code: String
    let message: String
}

private struct APIErrorEnvelope: Decodable {
    let error: APIErrorBody
}

struct RobotAPIError: LocalizedError {
    let message: String

    var errorDescription: String? { message }
}

@MainActor
final class AppModel: ObservableObject {
    static let defaultRobotURL = "http://192.168.1.50:8787"
    static let defaultPairingCode = "246810"

    private static let robotDefaultsKey = "yuan_note.robot_url.v2"
    private static let llmBaseDefaultsKey = "yuan_note.llm_base_url"
    private static let llmModelDefaultsKey = "yuan_note.llm_model"
    private static let pairingKeychainAccount = "pairing_code"
    private static let apiKeychainAccount = "llm_api_key"

    @Published private(set) var robotURLString: String
    @Published private(set) var pairingCode: String
    @Published private(set) var llmBaseURL: String
    @Published private(set) var llmModel: String
    @Published private(set) var apiKey: String
    @Published private(set) var sessionInstanceID = 0
    @Published var reloadNonce = 0

    init(defaults: UserDefaults = .standard) {
        let environment = ProcessInfo.processInfo.environment
        let savedURL = defaults.string(forKey: Self.robotDefaultsKey)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let environmentURL = environment["YUAN_NOTE_ROBOT_URL"]?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        self.robotURLString = Self.normalizedString(
            from: environmentURL?.isEmpty == false ? environmentURL! :
                (savedURL?.isEmpty == false ? savedURL! : Self.defaultRobotURL)
        ) ?? Self.defaultRobotURL

        let environmentCode = environment["YUAN_NOTE_PAIRING_CODE"]?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let storedCode = KeychainStore.read(Self.pairingKeychainAccount)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        self.pairingCode = environmentCode?.isEmpty == false ? environmentCode! :
            (storedCode?.isEmpty == false ? storedCode! : Self.defaultPairingCode)

        let environmentBase = environment["YUAN_NOTE_LLM_BASE_URL"]?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let savedBase = defaults.string(forKey: Self.llmBaseDefaultsKey)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        self.llmBaseURL = environmentBase?.isEmpty == false ? environmentBase! :
            (savedBase ?? "")

        let environmentModel = environment["YUAN_NOTE_LLM_MODEL"]?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let savedModel = defaults.string(forKey: Self.llmModelDefaultsKey)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        self.llmModel = environmentModel?.isEmpty == false ? environmentModel! :
            (savedModel ?? "")

        let environmentKey = environment["YUAN_NOTE_LLM_API_KEY"]?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let storedKey = KeychainStore.read(Self.apiKeychainAccount)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        self.apiKey = environmentKey?.isEmpty == false ? environmentKey! :
            (storedKey ?? "")
    }

    var robotURL: URL? {
        Self.normalizedURL(from: robotURLString)
    }

    var hasStoredAPIKey: Bool {
        !apiKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    func reload() {
        reloadNonce += 1
    }

    func fetchRobotSettings(
        robotInput: String,
        pairingInput: String
    ) async throws -> RobotSettingsResponse {
        guard let baseURL = Self.normalizedURL(from: robotInput) else {
            throw RobotAPIError(message: "机器人地址格式不正确，请输入例如 http://192.168.1.50:8787")
        }
        let code = pairingInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !code.isEmpty else {
            throw RobotAPIError(message: "请输入机器人配对码")
        }
        let data = try await requestData(
            baseURL: baseURL,
            path: "api/settings",
            method: "GET",
            payload: nil,
            pairingCode: code
        )
        do {
            return try Self.makeDecoder().decode(RobotSettingsResponse.self, from: data)
        } catch {
            throw RobotAPIError(message: "机器人返回的设置格式不正确")
        }
    }

    func saveAndTest(
        robotInput: String,
        pairingInput: String,
        llmBaseInput: String,
        llmModelInput: String,
        apiKeyInput: String,
        llmEnabled: Bool
    ) async -> SettingsSaveOutcome {
        guard let baseURL = Self.normalizedURL(from: robotInput) else {
            return .failure("机器人地址格式不正确，请输入例如 http://192.168.1.50:8787")
        }
        let normalizedRobot = Self.normalizedString(from: robotInput) ?? robotInput
        let code = pairingInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !code.isEmpty else {
            return .failure("请输入机器人配对码")
        }
        let cleanBase = llmBaseInput.trimmingCharacters(in: .whitespacesAndNewlines)
        let cleanModel = llmModelInput.trimmingCharacters(in: .whitespacesAndNewlines)
        let newKey = apiKeyInput.trimmingCharacters(in: .whitespacesAndNewlines)
        if llmEnabled && (cleanBase.isEmpty || cleanModel.isEmpty) {
            return .failure("启用大模型时，需要同时填写 Base URL 和模型名称")
        }
        if !cleanBase.isEmpty, Self.normalizedURL(from: cleanBase) == nil {
            return .failure("大模型 Base URL 必须是有效的 http:// 或 https:// 地址")
        }
        let remoteBase = llmEnabled ? cleanBase : ""
        let remoteModel = llmEnabled ? cleanModel : ""

        do {
            _ = try await fetchRobotSettings(
                robotInput: normalizedRobot,
                pairingInput: code
            )

            var payload: [String: Any] = [
                "base_url": remoteBase,
                "model": remoteModel,
                "clear_api_key": false,
            ]
            if !newKey.isEmpty {
                payload["api_key"] = newKey
            }
            let configData = try await requestData(
                baseURL: baseURL,
                path: "api/settings/llm",
                method: "POST",
                payload: payload,
                pairingCode: code
            )
            struct SaveResponse: Decodable {
                let ok: Bool
                let llm: LLMSettingsSnapshot
                let message: String
            }
            let saved = try Self.makeDecoder().decode(SaveResponse.self, from: configData)
            guard saved.ok else {
                return .failure("机器人没有确认保存大模型配置")
            }

            persistLocalSettings(
                robotURL: normalizedRobot,
                pairingCode: code,
                llmBaseURL: remoteBase,
                llmModel: remoteModel,
                apiKey: newKey.isEmpty ? apiKey : newKey
            )

            guard llmEnabled && !remoteBase.isEmpty && !remoteModel.isEmpty else {
                return .success("已保存；大模型已关闭，机器人使用本地规则。")
            }

            do {
                let testData = try await requestData(
                    baseURL: baseURL,
                    path: "api/settings/llm/test",
                    method: "POST",
                    payload: [:],
                    pairingCode: code
                )
                let tested = try Self.makeDecoder().decode(LLMTestResponse.self, from: testData)
                return .success(
                    "已保存并连接成功 · \(tested.result.model) · \(tested.result.latencyMs) ms"
                )
            } catch {
                let detail = (error as? LocalizedError)?.errorDescription
                    ?? error.localizedDescription
                return .savedTestFailed("大模型配置已保存，但连接测试失败：\(detail)")
            }
        } catch {
            let detail = (error as? LocalizedError)?.errorDescription
                ?? error.localizedDescription
            return .failure(detail)
        }
    }

    private func persistLocalSettings(
        robotURL: String,
        pairingCode: String,
        llmBaseURL: String,
        llmModel: String,
        apiKey: String
    ) {
        let defaults = UserDefaults.standard
        defaults.set(robotURL, forKey: Self.robotDefaultsKey)
        defaults.set(llmBaseURL, forKey: Self.llmBaseDefaultsKey)
        defaults.set(llmModel, forKey: Self.llmModelDefaultsKey)
        KeychainStore.save(pairingCode, for: Self.pairingKeychainAccount)
        if apiKey.isEmpty {
            KeychainStore.delete(Self.apiKeychainAccount)
        } else {
            KeychainStore.save(apiKey, for: Self.apiKeychainAccount)
        }

        self.robotURLString = robotURL
        self.pairingCode = pairingCode
        self.llmBaseURL = llmBaseURL
        self.llmModel = llmModel
        self.apiKey = apiKey
        self.sessionInstanceID += 1
        self.reloadNonce += 1
    }

    private func requestData(
        baseURL: URL,
        path: String,
        method: String,
        payload: [String: Any]?,
        pairingCode: String
    ) async throws -> Data {
        let endpoint = baseURL.appendingPathComponent(path)
        var request = URLRequest(
            url: endpoint,
            cachePolicy: .reloadIgnoringLocalCacheData,
            timeoutInterval: 8
        )
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if !pairingCode.isEmpty {
            request.setValue(pairingCode, forHTTPHeaderField: "X-Yuan-Note-Token")
        }
        if let payload {
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse else {
                throw RobotAPIError(message: "机器人返回了无效响应")
            }
            if http.statusCode == 401 {
                throw RobotAPIError(message: "配对码不正确，请在机器人设置中核对")
            }
            guard (200..<300).contains(http.statusCode) else {
                if let envelope = try? Self.makeDecoder().decode(APIErrorEnvelope.self, from: data) {
                    throw RobotAPIError(message: envelope.error.message)
                }
                throw RobotAPIError(message: "机器人返回 HTTP \(http.statusCode)")
            }
            return data
        } catch let error as RobotAPIError {
            throw error
        } catch let error as URLError {
            let message: String
            switch error.code {
            case .cannotConnectToHost:
                message = "机器人本地服务没有响应。请确认 Yuan_Note Skill 已启动，并检查机器人 IP 与端口 8787。"
            case .cannotFindHost:
                message = "找不到这台机器人，请检查机器人 IP 地址。"
            case .notConnectedToInternet:
                message = "iPad 没有连接 Wi-Fi，请连接与机器人相同的网络。"
            case .timedOut:
                message = "连接机器人超时，请检查机器人本地服务和 Wi-Fi。"
            case .networkConnectionLost:
                message = "网络连接中断，请重试。"
            default:
                message = "连接机器人失败：\(error.localizedDescription)"
            }
            throw RobotAPIError(message: message)
        } catch {
            throw RobotAPIError(message: "连接机器人失败：\(error.localizedDescription)")
        }
    }

    static func normalizedString(from input: String) -> String? {
        normalizedURL(from: input)?.absoluteString
    }

    private static func makeDecoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }

    static func normalizedURL(from input: String) -> URL? {
        var value = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return nil }
        let lowered = value.lowercased()
        if !lowered.hasPrefix("http://") && !lowered.hasPrefix("https://") {
            value = "http://\(value)"
        }
        guard var components = URLComponents(string: value),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              let host = components.host,
              !host.isEmpty else {
            return nil
        }
        components.scheme = scheme
        components.fragment = nil
        if components.path == "/" {
            components.path = ""
        } else if components.path.hasSuffix("/") {
            components.path.removeLast()
        }
        return components.url
    }
}
