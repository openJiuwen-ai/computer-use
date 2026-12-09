---
topics: ["foreground", "window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/background-pixels-20261018.zh-CN.md", "document-revision:bd4b3a661f25c980027ffa5080ed363f217e79d9"]
---

# 后台图树时序：根因、Codex 对照与观察契约修正

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

Bili 项目 exec411 只有 AX 全选生效，真实 BackSpace 消费未确认；Codex 点击后的恢复不能替它算通过。现有后台准备以 PSN 通知与 AX 状态建立窗口路由，尚未具备 Codex 已分析组件中的完整应用内部焦点模拟证据；不直接补入有真实鼠标副作用的 make-key 记录。CUA-0004／0005 保持各自诊断状态，尚不能据本项放行 GA。

## 机制与选择

2026-10-18，macOS26.6.1（25G76）／Apple Silicon。此报告只处理百度网盘和哔哩哔哩的图树冲突，不把后台键盘未消费、动态搜索编辑器重建或整个 GA 判为通过。

Bili 安装的 Electron Framework CFBundleVersion=22.3.27；该 tag DEPS 对应 Chromium108.0.5359.215。该版本官方文档 说明 macOS 完全遮挡可使页面 hidden，backgroundThrottling 默认开启；不能仅据默认值声称 Bili 没有改配置。

## 验证及边界

2026-10-18 晚间，A、B 分别只读复核上述原件，root 人工对照原 PNG 与 AX。B 核对独立 A 归档的240件原件尺寸及 SHA；当前5份 Python 运行文件、2份原生源码和驱动均匹配已验收指纹。没有新增桌面试验、替换构建或重跑既有测试，不将这次审阅重复计入覆盖次数。审计见 .artifacts/ga/20261018-sync-followup-a/audit.md 和 .artifacts/ga/20261018-sync-followup-root/b-review.md。

结论保持：图树冲突已定位至内容更新与后台绘制分离；同条件 Codex 也返回旧图，按当前 GA 目标只记录该限制，不追加强制重绘、自动抬窗或输入重放策略。此前观察说明的有限验收继续有效，不等同于后台像素同步已修复。只有出现同窗口、等价条件下 Codex 已显示新画面而项目仍旧的证据，才重开项目捕获差异定位；CUA-0004/0005 的输入问题继续独立处理。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/background-pixels-20261018.zh-CN.md`。 版本 `bd4b3a661f25c980027ffa5080ed363f217e79d9`。 内容摘要 `e4ca82e8c55fdf91`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bd4b3a661f25c980027ffa5080ed363f217e79d9/docs/archive/acceptance/2026-10/read/background-pixels-20261018.zh-CN.md)

[同月目录](INDEX.md)
