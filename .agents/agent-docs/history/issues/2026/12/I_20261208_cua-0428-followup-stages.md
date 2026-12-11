---
topics: ["window-observation"]
relations:
  follows: ["I_20261208_0335_cua-0428-d12-026-project-settings-menu-foreground"]
sources: ["cua_issues:issues/CUA-0428/issue.md#L42", "cua_issues:issues/CUA-0428/issue.md#L79"]
---

# [macOS] Kdenlive 项目设置 AXPress 依赖窗口置前 · 调查与处置补记

原卡 `CUA-0428` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为后台菜单接收者准备。 P4。

原 Project Settings 点击和显式 AXPress 没有派发，后者直接给出文档上下文不能在后台准备的错误。原窗置前后，同一 AXPress 打开设置。

此步的前台依赖成立。当前源码只在接收者尚未确认时准备文档，REAPER 对照已证明旧文档门槛可以误拒。Kdenlive 原轮尚缺后台接收者已确认以及候选跳过门槛后的原操作证据。

原件 `cua_issues:issues/CUA-0428/issue.md#L42`。

## 同一版本项目设置的后台修前修后对照

按原卡更新日编目，段落未给出独立日期。

原 Kdenlive 24.08.3 发布包重现了独立于操作链的 Solid 设备初始化崩溃。用发行版提供的隔离设备夹具与自有空白项目目录启动，应用进程和主文档恢复可观察。三组对照保持此配置，仅切换驱动与实际前台。

原批次相同的 8e7fd 驱动在后台对原 Project Settings 普通元素点击再次报告文档上下文不能在后台准备，零派发；窗口仍正常。最终驱动同一范围、同一项、同一后台条件下一次通过 macos.menuAction.AXPress 打开原设置，独立见证一直在前台。最终驱动的同类前台对照也通过。通用修复只用已经确认的原生菜单接收窗口，避免再要求整份文档为已确认窗口准备。结论覆盖设置菜单；原完整关键帧任务还受素材后续应用崩溃影响。 共用菜单接收者机制 实机证据

原件 `cua_issues:issues/CUA-0428/issue.md#L79`。

[原记录 · \[macOS\] Kdenlive 项目设置 AXPress 依赖窗口置前](I_20261208_0335_cua-0428-d12-026-project-settings-menu-foreground.md) · [同月目录](INDEX.md)
