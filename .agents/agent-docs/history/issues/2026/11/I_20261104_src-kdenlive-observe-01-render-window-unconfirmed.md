---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/KDENLIVE-OBSERVE-01-render-window-unconfirmed.md"]
---

# KDENLIVE-OBSERVE-01：部分目录中固定窗口未确认，不能直接推断渲染器销毁

原始问题快照 `KDENLIVE-OBSERVE-01-render-window-unconfirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

目录partial时原固定窗口未确认不等于销毁；随后独立候选窗和原工程可读，不证明当刻可直接投递，多个案例仅同错误文案。


## 定位或复核

状态：待归因；未修复。priority: null。最终归属、优先级和关闭由 root 决定；本卡不以任务部分完成反推 SDK 缺陷。

109-8d / D12-029：041输出路径partial之后，042/045对原render只读返回FixedWindowUnconfirmed: The fixed working window is missing from the partial current directory，无输入派发。043/046桌面图发现独立未命名窗口；047提示需显式选择实例；048可读路径候选窗且reported input为该窗。049 Escape后，050原工程完整树/图仍可取，但current unknown、reported input outside，另有独立窗口。


来源 `cua_issues:historical/source-records/cua-dataset/KDENLIVE-OBSERVE-01-render-window-unconfirmed.md`。

[同月目录](INDEX.md)
