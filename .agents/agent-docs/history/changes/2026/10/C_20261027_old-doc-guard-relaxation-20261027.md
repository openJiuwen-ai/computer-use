---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/guard-relaxation-20261027.zh-CN.md", "document-revision:f17631d686e626a45e4ddf7376b171cd96e32e39"]
---

# 后台操作拦截的独立放宽实验

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

部分拦截确实过强，但放宽拦截不能解决全部失败。

后台 Qt 按钮的坐标点击 · 因目标不在系统前台而拒绝，零派发 · 一次按下／释放触发一次真实按钮回调；前台、全局鼠标和保护字段保持原状 · 存在明确的误拦截

## 验证及边界

Codex CUA REPL 独立读取确认主题、日期、时间和 AX 焦点。对同一时间列表，Codex 执行“打开时间列表 → 点击 17:45 文本元素”后，返回中时间仍为 18:00，列表仍在 AX 树中，未得到成功选择。

这个对照只说明 Codex 的这一条尝试也没有完成选择，不证明应用本身无法操作，也不证明两边事件构造相同。我们的放宽版点击后列表关闭，Codex 这次点击后列表仍存在，二者效果仍有差别。下一轮应定位实际弹出窗口的事件路由与接收，而非继续按返回是否报错评判成功。

原件涉及 实验方法与版本、可核查证据、Codex 对照及解释边界、后续修改应收敛到的范围、同日后续诊断。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/guard-relaxation-20261027.zh-CN.md`。 版本 `f17631d686e626a45e4ddf7376b171cd96e32e39`。 内容摘要 `94ffd9dc022646ab`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f17631d686e626a45e4ddf7376b171cd96e32e39/docs/archive/acceptance/2026-10/control/guard-relaxation-20261027.zh-CN.md)

[同月目录](INDEX.md)
