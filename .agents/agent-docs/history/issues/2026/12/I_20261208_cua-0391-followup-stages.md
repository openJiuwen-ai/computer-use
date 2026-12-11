---
topics: ["project-evolution"]
relations:
  follows: ["I_20261207_2150_cua-0391-d16-018-terminal-launcher-public-ax"]
sources: ["cua_issues:issues/CUA-0391/issue.md#L42"]
---

# [macOS] JupyterLab Launcher 可见 Terminal 卡片未在公开树给出操作引用 · 调查与处置补记

原卡 `CUA-0391` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为观察采集。 优先级待证。

固定 JupyterLab 4.1.5 的原依赖锁和本机 Chrome 后，DOM 确认卡片是可聚焦 DIV，CDP 给出名为 Start a new terminal session 的 generic 节点，原生 AX 和 SDK 都交付该容器以及 Terminal 文本。原批次驱动首次观察缺两者。

原夹具仅等待主 Dock 存在，本次等待具体卡片。本次加载的驱动版本也不同。截图点第一次打开终端的事实仍成立。

原件 `cua_issues:issues/CUA-0391/issue.md#L42`。

[原记录 · \[macOS\] JupyterLab Launcher 可见 Terminal 卡片未在公开树给出操作引用](I_20261207_2150_cua-0391-d16-018-terminal-launcher-public-ax.md) · [同月目录](INDEX.md)
