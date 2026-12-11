---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/post-action-observation-reuse.zh-CN.md", "document-revision:53377d6238dc9260170d5327049e97cda714ff89"]
---

# 动作后观察的复用

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

2026-09-24 的 task-08-menu-api 第 36 次调用中：

openMenu() 因交互窗口已变化而拒绝，回执为 effect: none。不能把新出现的 Open 面板归因于这次未发送的动作。

## 验证及边界

协议夹具复现“动作拒绝 → 显式读到新弹窗 → 自动反馈”。若错误地再次自动读取，夹具会直接退出，模拟引用丢失；修复后仅发出显式读取，保留弹窗树、窗口目录、两类截图和下一轮可用的引用。另检查旧父窗口、新动作、菜单、子树、不同 App 等不可复用场景。夹具和测试均不操作真实桌面。

反馈套件 21 项通过；将隔离构建中的反馈实现替换回旧版后，新增回归准确失败于多发一次 readApp。集成检查 npm run check 通过，npm test 320 项通过。尚未将本修复计为真实 OSWorld 任务通过。

原件涉及 已确认的问题、复用规则、验收与剩余边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/post-action-observation-reuse.zh-CN.md`。 版本 `53377d6238dc9260170d5327049e97cda714ff89`。 内容摘要 `d8d22791438ef3de`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53377d6238dc9260170d5327049e97cda714ff89/docs/archive/acceptance/post-action-observation-reuse.zh-CN.md)

[同月目录](INDEX.md)
