---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMREAD-IMAGE-01-app-image-discovery-enters-ax-content.md"]
---

# VMREAD-IMAGE-01：显式 App image 目录发现仍进入 AX 控件子树

原始问题快照 `VMREAD-IMAGE-01-app-image-discovery-enters-ax-content`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决。8d 最终包实机冷启动 App／Window 图像观察及首次 Window Open→选择器→Cancel 全链通过；显式图像目录保持不读取控件正文。

原问题是公开 App.read(view="image") 虽不请求 nodes 正文，macOS surfaces 仍先 provider ensure，再递归 AXChildren 发现窗口；helper 只为 Windows nativeReadIsolation 编码 includeAccessibility:false，macOS 图像意图丢失。另两处公共编排遗漏为 StartupDirectory 与 WindowChoice 复核默认 surfaces。


来源 `cua_issues:historical/source-records/cua-dataset/VMREAD-IMAGE-01-app-image-discovery-enters-ax-content.md`。

[同月目录](INDEX.md)
