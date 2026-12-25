# Yuan_Note v0.2.0 部署与验收

## 1. 准备 RPK

在仓库根目录编辑 `Yuan_Note/skills/Yuan_Note/src/main.py` 顶部：

```python
DEF_LOCAL_HOST = "0.0.0.0"
DEF_LOCAL_PORT = 8787
DEF_LOCAL_API_TOKEN = "改成一串自己的配对码"
DEF_MODE = "menu"
```

然后重新打包：

```bash
python3 -m Yuan_Note.tools.pack
```

产物：

- `Yuan_Note/release/Yuan_Note_Q1.rpk`
- `Yuan_Note/release/Yuan_Note_T1_Pro.rpk`

两个包的 `package_name` 都是 `Yuan_Note`，版本 `0.2.0`。

## 2. PrimeConsole 导入检查

在 PrimeConsole“Skill 验证”中导入对应 RPK，确认：

- 包名：`Yuan_Note`
- 版本：`0.2.0`
- 机型：`q1` 或 `t1`
- 原子能力：
  - `预设动作 prime.motion.preset`
  - `音频采集 prime.audio.capture`

没有电脑端 `8765` 服务也可以导入和验证包结构。

## 3. 部署到机器人

1. 确认机器人连接家庭/办公 Wi-Fi。
2. 通过 PrimeConsole 将对应 RPK 部署到已授权机器人并启动。
3. 在机器人日志中确认：

```text
LOCAL_SERVER_READY host=0.0.0.0 port=8787 auth=True
YUAN_NOTE_START mode=menu model=q1
```

若出现：

```text
LOCAL_SERVER_ERROR port=8787
```

说明固件禁止监听端口或端口被占用，需要更换 `DEF_LOCAL_PORT`，并检查平台是否允许 Python Skill 接受局域网连接。

## 4. 检查机器人局域网访问

从与机器人同一个 Wi-Fi 的设备查看机器人 IP，例如 `192.168.1.50`：

```bash
curl http://192.168.1.50:8787/api/health
```

再用配对码检查设置接口：

```bash
curl -H 'X-Yuan-Note-Token: 你的配对码' \
  http://192.168.1.50:8787/api/settings
```

成功时返回机器人名字、版本 `0.2.0` 和脱敏的 `llm` 设置。如果连接失败，检查：

- iPad 和机器人是否在同一 Wi-Fi/网段。
- 机器人 Wi-Fi 是否开启客户端隔离。
- 端口是否与 `main.py` 中一致。
- 平台/固件是否允许 Skill 监听 0.0.0.0。

## 5. 配置 iPad App

安装 `Yuan_Note/ios` 构建的 v0.2.0 App 后：

1. 打开右上角齿轮。
2. 填写机器人地址，例如 `http://192.168.1.50:8787`。
3. 填写配对码。
4. 关闭或开启“大模型”：
   - Base URL，例如 `https://api.openai.com/v1`
   - 模型名称
   - API Key（可不填以保留机器人已有 Key）
5. 点击“保存并测试”。

App 内部依次执行：

```text
GET  /api/settings          验证机器人地址与配对码
POST /api/settings/llm      保存 LLM Base URL / 模型 / API Key
POST /api/settings/llm/test 让机器人直接调用模型测试连通性
```

成功提示示例：

```text
已保存并连接成功 · model-id · 420 ms
```

若提示“配置已保存，但连接测试失败”，配置仍然已保存，机器人暂时回退本地规则；根据错误检查 Base URL、模型名、Key、机器人外网访问和模型服务限制。

## 6. 功能验收

### 语音记录

对机器人说：

```text
小元小元，提醒我下午三点钟去健身
```

检查日志：

```text
ASR_CAPTURED source=capture_utterance
SAY ...
MOTION model=q1 accepted=True
```

iPad App 页面应出现“去健身”的待办。

### 大模型生效

配置大模型后，记录一条本地规则难以理解的说法；机器人日志和模型服务请求应证明调用了模型。将 Key 改错或断开网络后，再记录一条普通提醒，机器人应回退本地规则并正常保存。

### 提醒

把一条事项设为即将到期，保持 iPad 锁屏或退出 App；机器人仍应在到点后播报，并标记已提醒。这是“无电脑、机器人独立运行”的核心验收项。

### 会议

1. 对机器人说“开始会议，项目复盘”。
2. 逐段发言，可说“小王：决定周五前完成原型”。
3. 说“结束会议”。
4. 在 iPad 的会议页检查摘要、决定、行动项和原始发言。

### 配对保护

在 iPad 输入错误配对码，应返回“配对码不正确”；无配对码请求 `/api/settings` 应返回 401。

## 7. 不用真机的本地联调

在电脑上启动与机器人相同的嵌入式服务：

```bash
python3 -m Yuan_Note.skills.Yuan_Note.src.yuan_note_core.runtime \
  --host 0.0.0.0 --port 8787 \
  --data-dir /tmp/yuan_note_dev \
  --token 246810
```

iPad App 临时填写电脑 IP 和端口 `8787`、配对码 `246810`，即可验证 App 页面、设置、Keychain 和模型配置流程。该命令仅用于开发联调；真机运行时由 RPK 自动启动同样的服务。

## 8. 常见问题

- **App 连不上机器人：** 检查 Wi-Fi、机器人 IP、`LOCAL_SERVER_READY` 日志和 8787 端口。
- **配对码错误：** 核对 `DEF_LOCAL_API_TOKEN` 与 App 输入。
- **大模型测试失败：** 核对 Base URL 是否包含兼容路径（例如 `/v1`）、模型名称、Key 及机器人外网连接。
- **语音没有结果：** 确认 PrimeConsole 识别了 `audio.capture`，并检查 Lumina 的 `wait("asr_heard")` 与 `get_asr_result()` 是否返回最终文本。
- **iPad 锁屏后不提醒：** 这是异常；提醒应由机器人本地服务独立完成。检查 Skill 是否仍在运行以及平台是否终止了会话。
- **局域网安全：** 当前 HTTP 配置通道不加密，只在可信 Wi-Fi 使用，正式部署前更换默认配对码。
