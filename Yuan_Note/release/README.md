# Yuan_Note 发布包（v0.1.0）

- `Yuan_Note_Q1.rpk`：Q1 版，`package_name: Yuan_Note`，`robot_model: q1`
- `Yuan_Note_T1_Pro.rpk`：T1 Pro 版，`package_name: Yuan_Note`，`robot_model: t1`
- `SHA256SUMS.txt`：发布包校验值

## 使用前必须配置

当前源码发布包中的 `DEF_BACKEND_URL` 是占位地址 `http://192.168.1.100:8765`。直接导入可以完成包结构检查，但机器人无法连接实际 Yuan_Note 后端。

真机部署前请：

1. 启动 `python3 -m Yuan_Note.backend.server --host 0.0.0.0 --port 8765`。
2. 在 `skills/Yuan_Note/src/main.py` 顶部填写电脑真实局域网地址和可选令牌。
3. 在仓库根目录重新运行 `python3 -m Yuan_Note.tools.pack`。
4. 导入重新生成的 `.rpk` 并在 PrimeConsole / 真机完成验收。

详细流程见 [部署与验收流程](../docs/deployment.md)。

## 能力与边界

一个 `Yuan_Note` Skill 同时提供 Q1 与 T1 Pro 机型包，均支持语音提醒、注意事项清单、会议纪要、TTS 到期提醒、离线文本暂存和手机 Web 汇总。默认只保存语音识别文本，不保存原始音频；默认在机器人当前位置提醒，移动靠近需另接导航桥接服务。
