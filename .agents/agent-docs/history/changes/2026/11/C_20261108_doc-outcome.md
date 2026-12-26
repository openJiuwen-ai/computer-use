---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d15-061-fixed-root-live/live-worker01-001/outcome.zh-CN.md"]
---

# Worker01 第一次固定窗口对照记录

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

候选与基线的同签名驱动实机包均有部署回执。实际操作仅用基线 SDK 77d7485 / 签名驱动 2168d4a… 准备私有 QGIS 4.2.3。因真实 Qt 属性对话框无法通过独立前置检查，测量侧未发送搜索框点击。自然 A/B、受控 A/B、旧属性窗替换负例和独立 relay reset A/B 均未执行。

私有 QGIS PID30192，进程出生 1794165216:768245，主窗 CG9720，属性窗 CG9742。仅导入自有 parts，原件 SHA 保持 b9409453…。Data Source Manager 通过进程定向快捷键 shift+super+v 打开。主窗 fresh screenshot 上双击唯一 parts 行实际打开属性窗。

## 验证及边界

精确私有 PID 的一秒 sample 成功。主线程 758 次样本共同经过 QgisApp::showLayerProperties → QDialog::exec。以下反复出现 Qgs3DIconGenerator::generateThumbnailForMaterial → renderMaterial → QEventLoop::exec，可见 12 层材料缩略图渲染调用嵌套。此时 QGIS 主线程仍在实际应用回调内，独立 AX 也不可用。

原件涉及 本轮已实际确认、同时取得的进程证据。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d15-061-fixed-root-live/live-worker01-001/outcome.zh-CN.md`。 内容摘要 `052138a5cb60d5ce`。

[同月目录](INDEX.md)
