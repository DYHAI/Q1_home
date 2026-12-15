# Yuan_Note 部署与验收流程

## 1. 准备电脑后端

要求 Python 3.9+。在仓库根目录启动：

```bash
python3 -m Yuan_Note.backend.server \
  --host 0.0.0.0 \
  --port 8765 \
  --db Yuan_Note/data/yuan_note.db
```

确认终端输出监听地址、数据库路径、时区与 LLM 状态。本机验证：

```bash
curl -s http://127.0.0.1:8765/api/health
```

查询电脑局域网 IP，例如 macOS：

```bash
ipconfig getifaddr en0
```

假设得到 `192.168.1.20`，手机在同 Wi-Fi 下打开 `http://192.168.1.20:8765/`。如果打不开，检查：

1. 路由器是否开启了 AP 隔离或访客网络隔离。
2. 电脑防火墙是否允许 TCP 8765 入站。
3. 手机访问的是否是电脑 Wi-Fi 网卡的 IP，而不是 VPN 或虚拟网卡地址。

共享网络建议启用访问令牌：

```bash
export YUAN_NOTE_API_TOKEN='替换为自己的随机令牌'
python3 -m Yuan_Note.backend.server --host 0.0.0.0 --port 8765
```

## 2. 可选：启用大模型

不配置也可完整使用本地规则。配置 OpenAI 兼容接口时：

```bash
export YUAN_NOTE_LLM_BASE_URL='https://your-endpoint/v1'
export YUAN_NOTE_LLM_API_KEY='your-key'
export YUAN_NOTE_LLM_MODEL='your-model'
python3 -m Yuan_Note.backend.server --host 0.0.0.0 --port 8765
```

健康接口中的 `llm_enabled` 应为 `true`。注意：只有启用后，语音转写文本才会发送到该服务；原始音频不会发送。

## 3. 配置 Q1 / T1 Pro Skill

打开唯一的 Skill 源码 `Yuan_Note/skills/Yuan_Note/src/main.py`，修改文件顶部：

```python
DEF_BACKEND_URL = "http://192.168.1.20:8765"
DEF_API_TOKEN = ""             # 后端启用令牌时填写相同值
DEF_MODE = "menu"              # 默认守护会话
DEF_OUTBOX_PATH = "/tmp/yuan_note_outbox.jsonl"
DEF_APPROACH_URL = ""          # 可选：ROS 2 导航桥接地址
DEF_APPROACH_TARGET = "主人"   # 可选：桥接服务识别的目标名称
```

真机通常不会透传环境变量，因此重要地址直接改顶部常量最可靠。若运行环境支持环境变量，可用 `YUAN_NOTE_BACKEND_URL`、`YUAN_NOTE_API_TOKEN`、`YUAN_NOTE_MODE`、`YUAN_NOTE_APPROACH_URL`、`YUAN_NOTE_OUTBOX_PATH` 覆盖默认值。

## 4. 打包并验证 RPK

在仓库根目录：

```bash
python3 -m Yuan_Note.tools.pack
python3 -m zipfile -l Yuan_Note/release/Yuan_Note_Q1.rpk
python3 -m zipfile -l Yuan_Note/release/Yuan_Note_T1_Pro.rpk
```

两个包根目录都应直接包含：

```text
cfg/pkg.yaml
readme.md
skill.md
src/main.py
```

核对 `cfg/pkg.yaml`：

- Q1：`package_name: Yuan_Note`，`robot_model: q1`
- T1 Pro：`package_name: Yuan_Note`，`robot_model: t1`

## 5. 导入 PrimeConsole 与真机

1. 先在 PrimeConsole 导入 `Yuan_Note_Q1.rpk` 或 `Yuan_Note_T1_Pro.rpk`，确认包名、版本 `0.1.0` 和结构识别正常。
2. 连接已授权的目标机器人，手动启动 Yuan_Note Skill。
3. 观察日志应出现 `YUAN_NOTE_START mode=menu model=q1|t1_pro`，而不是连接超时。
4. 听到启动问候后，说“小元小元，提醒我下午三点钟去健身”。确认机器人播报“已记录：去健身……”，并做对应确认动作：Q1 为“挥手”，T1 Pro 为“右手挥手”。
5. 在手机页面刷新，核对新事项、原话、时间和完成按钮。

如果未连接真机，可在开发电脑上运行自动化模拟：

```bash
python3 -m unittest Yuan_Note.tests.test_skills -v
```

该测试使用注入的模拟 `robot` 对象和真实本地 HTTP 服务，验证 Skill 的采集、请求、TTS、确认动作与提醒标记流程。

## 6. 功能验收

### 清单与提醒

- “小元小元，提醒我下午三点钟去健身” -> 今天 15:00 到期，手机待办可见。
- “小元小元，提醒我等会在京东上进行买菜” -> 默认 30 分钟后到期。
- “记一下，要买牛奶和鸡蛋” -> 进入清单，无提醒时间。
- 到点后由 `reminder` 或默认守护会话语音播报一次，状态变为已提醒。
- 手机上点“完成”后，事项进入已完成列表，可点“恢复待办”。

### 会议

1. 对机器人说“开始会议，项目复盘”。
2. 发言前可明确说“小王：决定周五前完成原型”“小李：我负责联系供应商”。
3. 说“结束会议”。
4. 手机会议页应出现摘要、决定事项、行动项、参与者和可展开的原始发言。

### 断网队列

1. 暂停电脑后端。
2. 对机器人记录一条提醒，确认播报“已先保存在机器人本地”。
3. 重启后端并再次启动 Skill，日志应出现 `OUTBOX_FLUSHED`，手机页面出现待办。
4. 验证结束后可按需清理机器人上的 `/tmp/yuan_note_outbox.jsonl`。

## 7. 可选：接入靠近提醒

没有另行部署导航服务时，保持 `DEF_APPROACH_URL = ""`，机器人会在当前位置提醒。

若接入导航桥接：

1. 桥接服务需自行处理地图、目标人员选择、避障和急停。
2. 收到 `yuan_note.reminder.approach` 事件后执行靠近；确认安全到达后返回 `{"arrived": true}`。
3. 到达失败、超时或返回其他内容时，Yuan_Note Skill 会回退为原地提醒。

这一步属于单独的系统集成，不会被 Yuan_Note Skill 自动假定为已实现。

## 8. 常见问题

- **机器人提示无法连接 Yuan_Note 服务：** 检查 `DEF_BACKEND_URL` 是否仍为占位 `192.168.1.100`、机器人和电脑是否同网段、电脑防火墙是否放行 8765。
- **手机提示访问令牌不正确：** 核对后端 `YUAN_NOTE_API_TOKEN` 和机器人 `DEF_API_TOKEN`；手机在提示框中重新输入。
- **没有语音识别结果：** 普通 Skill 的 `capture_utterance` 能力取决于目标固件；日志出现 `ASR_UNAVAILABLE` 时需按官方接口指南接入支持 ASR 的运行路径。
- **会议参与者显示未标注：** 单麦克风未提供说话人标签；发言前加“姓名：”或接入上游说话人分离。
- **提醒会话结束后不再响：** 普通 Skill 会话默认最长 8 小时，结束后需重新启动；资料包未提供全天候后台守护接口。
