---
topics: ["foreground", "verification"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261018-182150-Asia-Shanghai-independent-a-v3/verification.md"]
---

# A 独立验收：后台窗口像素的时间边界

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18，A [本机路径]；B /root 在 A 实机阶段仅离线工作。结论限于 CUA-0006：观察说明通过，可接受物理绘制限制；不称后台重绘已修复，不关闭 CUA-0004/0005，不作 GA 判定。

HEAD ec98eb20b0d23d3323674628e7205785a3aa73e4 加 B 工作区修改。macOS 26.6.1/25G76、arm64。正式 MCP 服务来自本仓库 .venv/bin/python3 -m computer_use.mcp（PID 69232）。

## 验证及边界

两应用各三轮是在同一准备好的窗口中更换三个独立ASCII值，每次分别读回；不是三次冷启动或三次独立重建输入响应链。没有用本轮覆盖代替输入卡的原条件验收。总览仅作窗口上下文，未作坐标输入依据。onScreen=true和ownerForeground=false均未被说成遮挡或旧帧的证明；false对照也实际反驳“后台必旧”。离屏false、unknown状态、其他系统／浏览器未实机覆盖。

完整窗口原件、Codex原始AX/PNG、逐操作账本及原日志精确选段均在本目录。*.capture.json是原mappingproxy的JSON字符串表示；新增*.capture.normalized.json仅移除字面包装，原件不改。所有PNG保持工具返回字节。project-journal-phase1.index.json定位exec61–91，最终展示索引定位exec92–97。fixture-source/保留小量源与97个依赖文件指纹，未把382MB运行时或profile复制到问题库。

原件涉及 构建和模式、实测结果、边界与原件、清理与交接。

原件 `cua_issues:issues/CUA-0006/evidence/20261018-182150-Asia-Shanghai-independent-a-v3/verification.md`。 内容摘要 `219d381bf9025bd6`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
