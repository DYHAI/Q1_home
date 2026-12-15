# Yuan_Note iPadOS / iOS App（v0.2.0）

原生客户端使用 SwiftUI + `WKWebView` + Keychain。它直接连接机器人本地服务，不依赖电脑后端。

## 设置项

- 机器人地址，例如 `http://192.168.1.50:8787`
- 配对码（默认 `246810`，应与机器人 `DEF_LOCAL_API_TOKEN` 一致）
- 启用/关闭大模型
- 大模型 Base URL
- 模型名称
- API Key

点击“保存并测试”后，App 依次调用：

```text
GET  /api/settings
POST /api/settings/llm
POST /api/settings/llm/test
```

## 存储位置

- 机器人地址、Base URL、模型名称：`UserDefaults`
- 配对码、API Key：**Keychain**
- API Key 不写入 `UserDefaults`，不输出到日志

API Key 会通过可信局域网 HTTP 发送给机器人，机器人将其保存在权限 `0600` 的 `settings.json`，以便 iPad 锁屏时仍可调用大模型。

## 工程信息

- Xcode 工程：`YuanNote.xcodeproj`
- Scheme：`YuanNote`
- Bundle ID：`com.dyhai.yuannote`
- 显示名称：`Yuan_Note`
- 最低系统：iOS / iPadOS 17.0
- 开发团队：`2LQ4NPKLA4`（Personal Team）
- 支持设备：iPhone 与 iPad

## 联调环境变量（可选）

模拟器或调试启动时可用环境变量覆盖本地默认值，不会改变生产默认值：

```text
YUAN_NOTE_ROBOT_URL=http://192.168.5.5:8787
YUAN_NOTE_PAIRING_CODE=246810
YUAN_NOTE_LLM_BASE_URL=https://example.com/v1
YUAN_NOTE_LLM_MODEL=model-id
YUAN_NOTE_LLM_API_KEY=sk-...
```

## 构建与安装

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
  xcodebuild \
  -project Yuan_Note/ios/YuanNote.xcodeproj \
  -scheme YuanNote \
  -configuration Debug \
  -destination 'platform=iOS,id=<DEVICE_UDID>' \
  -derivedDataPath /tmp/YuanNoteDerivedData \
  -allowProvisioningUpdates \
  -allowProvisioningDeviceRegistration \
  build
```

安装并启动：

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
  xcrun devicectl device install app \
  --device <DEVICE_UDID> \
  /tmp/YuanNoteDerivedData/Build/Products/Debug-iphoneos/YuanNote.app

DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer \
  xcrun devicectl device process launch \
  --device <DEVICE_UDID> \
  --terminate-existing \
  com.dyhai.yuannote
```

Personal Team 开发签名通常 7 天到期，到期后需要重新构建安装。
