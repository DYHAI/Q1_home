# Q1 Home

这是一个面向家庭办公和学习场景的办公陪伴机器人实验版，包含：

- 每 2 小时一次的久坐提醒与约 1 分钟的起身操
- 每 1 小时一次的喝水提醒
- 每 45 分钟一次的 20 秒护眼提醒
- 本地加速模拟器
- 自动化验证
- 可打包为 `office_wellness_q1.rpk` 的 Skill 工程
- 可连续演示三项功能的现场演示包 `office_wellness_q1_demo.rpk`
- T1 Pro 正式定时版 `office_wellness_t1_pro.rpk`
- T1 Pro 现场演示版 `office_wellness_t1_pro_demo.rpk`
- T1 Pro 双足专用最终演示包 `Final_T1_Pro_Biped.rpk`

## 快速实验

在仓库根目录运行：

```bash
python3 simulate.py \
  --stand-seconds 2 \
  --water-seconds 1 \
  --eye-seconds 1 \
  --eye-rest-seconds 1 \
  --session-seconds 5 \
  --max-stand 1 \
  --max-water 1 \
  --max-eye 1
```

模拟器会显示语音、动作 ID 和提醒流程，并验证脚本能完整结束。

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## 打包

```bash
python3 pack.py office_wellness_q1
python3 -m zipfile -l office_wellness_q1.rpk
```

现场演示版：

```bash
python3 pack.py office_wellness_q1_demo
python3 -m zipfile -l office_wellness_q1_demo.rpk
```

T1 Pro 两个版本：

```bash
python3 pack.py office_wellness_t1_pro
python3 pack.py office_wellness_t1_pro_demo
```

当前四个最新 `.rpk` 已集中放在：

```text
release/rpk-2026-12-10/
```

该目录同时包含 `SHA256SUMS.txt`，可用于核对文件完整性。

双足专用最终包位于：

```text
release/Final_T1_Pro_Biped/
```

真机部署前请阅读 [DEPLOYMENT.md](DEPLOYMENT.md)。

## 演示文件

- `media/office-guardian-demo.mp4`：完整动作演示视频
- `media/office-guardian-poster.jpg`：视频封面
- `media/office-guardian-demo.html`：可编辑的演示运行页
- `media/office-guardian-demo-rpk.mp4`：与现场演示版 RPK 一致的动作视频
- `media/office-guardian-demo-rpk-poster.jpg`：现场演示版视频封面

