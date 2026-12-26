---
topics: ["foreground", "build-runtime"]
relations:
  related: ["I_20261121_cua-0211-p4-obsidian-cold-launch"]
sources: ["cua_issues:issues/CUA-0253/issue.md"]
---

# [macOS] 原版签名应用后台/隐藏启动仍取得前台

原问题号 `CUA-0253`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

独立 VS Code、Obsidian 等启动后真实用户前台变更，守卫中止或启动另计 P4。


## 原记录的归因与证据

系统启动标志无法控制应用后续自主前台行为；旧基准 VS Code CLI 还复用了用户进程。 P187 校验过的 Obsidian 安装 JavaScript 通过普通窗 Electron show() 触发会激活应用的原生 Show；旧实机没有捕获实际调用栈。


## 证据范围

缺通用可证明冷启动后台的机制。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0253/issue.md`。

[相关 · \[macOS\] 原版 Obsidian 冷启动即便要求隐藏仍取得前台](I_20261121_cua-0211-p4-obsidian-cold-launch.md) · [同月目录](INDEX.md)
