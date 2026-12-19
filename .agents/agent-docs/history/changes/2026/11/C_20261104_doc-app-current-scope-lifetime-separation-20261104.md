---
topics: ["window-observation"]
sources: ["cua-docs:app-current-scope-lifetime-separation-20261104.zh-CN.md"]
---

# App 当前观察／查询范围与历史 Window 生命周期分离

研发或验收记录。日期 2026-11-04 采用来源标明的日期。

2026-11-04，工作树 [本机路径]；本项只改 Python，不改变 macOS 选路或原生优先级。对应当前可靠性整改中的窗口生命周期、观察交付与一次调用内技术恢复。以下单元回归不代表 GA 或真实任务链完成。

专项诊断 popup-ab-1/B-local-activity/diagnostic-newform-read（executionId=8）报 FixedWindowUnconfirmed。日志：[本机路径]。

## 机制与选择

App display selection 在没有明确 focused root、历史 primary 只有 native 行、且只有一个当前可读 AX root 时，选择该可读 root。它只选择观察主视图，不改绑 Window 或旧 Element。

App 内容 acquisition 内部的 fixed selector 若因明确 FixedWindowInvalidated／Unconfirmed 失败，外层消费对应对象证据，并复用错误携带的同会话、同应用目录选择当前 App primary。继续在原调用内采集缺失部分；没有额外整目录轮询、固定等待或输入重放。

原件 `cua-docs:app-current-scope-lifetime-separation-20261104.zh-CN.md`。 内容摘要 `e2690f9bca3f1841`。

[同月目录](INDEX.md)
