# Yuan_Note

面向家庭办公、孩子写作业和小型会议的机器人语音备忘录 Skill。`v0.2.0` 采用 **机器人本地直连模式**：机器人自己运行解析器、SQLite、HTTP API 和可选大模型客户端，iPad App 直接连接机器人，不再需要电脑后端。

产品定位、能力现状、声明边界和后续路线见 [产品说明书](docs/product-manual.md)。

## 界面预览

<p align="center">
  <img src="docs/images/app-icon.png" width="180" alt="小元小熊 App 图标">
</p>

<p align="center"><sub>小元小熊 App Icon</sub></p>

![Yuan_Note 家庭可爱版 iPad App 界面](docs/images/app-screenshot.png)

## 当前架构

```text
iPad App（界面、配对、Keychain 配置）
                 │ 局域网 HTTP :8787 / 配对码
                 ▼
Q1 / T1 Pro 上的 Yuan_Note Skill
  ├─ 平台 ASR：robot.capture_utterance(...)
  ├─ 中文时间与待办解析
  ├─ SQLite：笔记与会议
  ├─ 本地 HTTP 服务与手机端页面
  ├─ 到点提醒、TTS 和确认动作
  └─ 大模型客户端
          │ HTTPS（可选）
          ▼
     大模型 API
```

- iPad 设置页填写机器人地址、配对码、大模型 Base URL、模型名和 API Key。
- API Key 保存在 iPad Keychain，不写入 `UserDefaults`。
- iPad 点击“保存并测试”后，通过配对连接把模型配置发送到机器人。
- 机器人把配置保存在权限为 `0600` 的 `settings.json`，并直接调用大模型。
- 大模型不可用或未配置时，机器人自动回退本地规则解析。
- 机器人独立完成到点提醒，即使 iPad 锁屏或离开 App 也不依赖 iPad 后台运行。

## 首版已实现

- 机器人平台 ASR 直接调用：`robot.capture_utterance(timeout)`，兼容无参数接口和 `wait("asr")` 回退。
- 中文口语时间解析，例如“小元小元，提醒我下午三点钟去健身”“提醒我等会在京东上进行买菜”。
- 没有时间的叮嘱作为普通注意事项进入清单，不虚构提醒时间。
- 机器人本地 SQLite 保存待办、提醒状态、会议发言和会议文档。
- 会议模式逐段采集发言，生成摘要、决定事项、行动项和参与者。
- 机器人到期轮询、TTS 播报和 Q1 / T1 Pro 确认动作。
- iPad 原生 App：加载机器人页面、配对设置、大模型配置、连接测试。
- API Key 在 iPad 使用 Keychain 保存；机器人端配置文件权限 `0600`。
- 保留原电脑后端目录用于开发、测试和旧版 Web 预览，但新 RPK 不依赖它。

## 目录结构

```text
Yuan_Note/
├── 资料包.md                       # 2026-12-11 开发者资料包
├── README.md
├── docs/
│   ├── architecture.md             # 机器人本地直连数据流与 API
│   ├── deployment.md               # 真机和 iPad 部署验收
│   └── product-manual.md           # 产品定位、能力现状与路线图
├── skills/
│   └── Yuan_Note/
│       ├── cfg/pkg.yaml
│       ├── skill.md
│       ├── readme.md
│       ├── resource/index.html     # 机器人本地提供的前端页面
│       └── src/
│           ├── main.py             # ASR、提醒、动作与 Skill 入口
│           └── yuan_note_core/     # 打包进 RPK 的解析/SQLite/HTTP/LLM
├── ios/                            # SwiftUI + WKWebView + Keychain 客户端
├── release/                        # Q1 / T1 Pro RPK 与 SHA256
├── tools/pack.py                   # 可复现 RPK 打包
├── tests/
└── backend/                        # 可选开发/旧版电脑服务，不参与新 RPK
```

## 本地开发测试（不需要真机）

可以直接在电脑上启动与机器人相同的嵌入式本地服务，用浏览器或 iPad 验证直连流程：

```bash
python3 -m Yuan_Note.skills.Yuan_Note.src.yuan_note_core.runtime \
  --host 0.0.0.0 \
  --port 8787 \
  --data-dir /tmp/yuan_note_dev \
  --token 246810
```

打开 `http://127.0.0.1:8787/`，页面访问令牌为 `246810`。这个命令只用于本地模拟机器人服务；真机运行时服务由 RPK 内的 `main.py` 自动启动。

## 打包与发布

```bash
python3 -m Yuan_Note.tools.pack
```

生成：

- `Yuan_Note/release/Yuan_Note_Q1.rpk`
- `Yuan_Note/release/Yuan_Note_T1_Pro.rpk`
- `Yuan_Note/release/SHA256SUMS.txt`

两个包的 `package_name` 都是 `Yuan_Note`，机型字段分别为 `q1` 和 `t1`。

## 真机部署要点

1. 修改 `skills/Yuan_Note/src/main.py` 顶部的 `DEF_LOCAL_API_TOKEN`，不要长期使用默认配对码 `246810`。
2. 重新运行 `python3 -m Yuan_Note.tools.pack`。
3. 在 PrimeConsole 导入对应 RPK，确认版本 `0.2.0`，原子能力同时包含：
   - `预设动作` / `prime.motion.preset`
   - `音频采集` / `prime.audio.capture`
4. 部署并启动机器人 Skill，日志应出现 `LOCAL_SERVER_READY host=0.0.0.0 port=8787`。
5. iPad App 填写机器人 Wi-Fi IP、端口 `8787`、配对码及大模型配置，点击“保存并测试”。

完整步骤见 [部署说明](docs/deployment.md)。

## 大模型配置

大模型配置由 iPad App 写入机器人：

- Base URL：例如 `https://api.openai.com/v1`
- 模型名称：例如目标平台支持的模型 ID
- API Key：可选；部分本地模型服务不需要 Key

机器人保存后立即调用 `POST /api/settings/llm/test` 验证连接。测试失败不会删除已保存的配置，机器人仍会使用本地规则处理笔记和会议。

## 安全与能力边界

1. **本地 HTTP 未加密。** 配对码会阻止未授权 API 调用，但当前局域网 HTTP 不提供传输加密，只应在可信 Wi-Fi 使用。
2. **API Key 发送并保存到机器人。** iPad 端使用 Keychain；机器人端保存在 `~/.yuan_note/settings.json`，权限 `0600`。如果 Key 不能落到机器人，机器人无法在脱离 iPad 时独立调用模型。
3. **普通 Skill 能否监听端口需要在目标固件实测。** 当前 macOS 模拟已验证服务、端口、SQLite、LLM 和设备连接；Q1/T1 真机仍需确认平台允许 Python Skill 绑定 `0.0.0.0:8787` 并接受局域网请求。
4. **Skill 生命周期限制。** 默认守护会话最长 8 小时；平台结束 Skill 后本地服务和提醒会停止，需要由平台重新启动。
5. **保存的是 ASR 文本。** 不保存原始音频；逐人会议识别仍需上游说话人标签或外部声学方案。
6. **靠近提醒仍需外部导航。** 默认原地 TTS；ROS 2 导航桥接接口保留。

## 测试

```bash
python3 -m unittest discover -s Yuan_Note/tests -v
```

覆盖本地 HTTP/SQLite、配对认证、大模型配置写入与回退、Q1/T1 Skill 流程、ASR 兼容、提醒、会议和 RPK 结构。
