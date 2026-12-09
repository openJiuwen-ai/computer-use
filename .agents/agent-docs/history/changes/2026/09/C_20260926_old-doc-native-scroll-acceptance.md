---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-scroll-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生分页滚动：实现与验收

研发或验收记录。日期 2026-09-26 采用来源标明的日期。

第 5 题重试中，模型成功点击了 35 次原生分页按钮，但 Element.scroll 只有滚轮路线，不能复用这些已暴露的原生能力。整页请求现在通过最近滚动区的标准水平／垂直滚动条关系，选择唯一的增页／减页子按钮，执行 AXPress。半页、坐标滚动及没有标准分页按钮的区域保留原滚轮路线。

每页重新解析当前按钮，兼容系统按需创建的轻量代理；确认区域、进程及窗口范围，拒绝已知的归属冲突、禁用状态、歧义和未知动作。子元素只作为滚动区定位锚点，子元素禁用不阻止其可用父区域滚动。每页可取消，错误后不重放成另一种输入。回执区分原生分页和滚轮，接受次数不伪装成已确认的位移。

## 验证及边界

npm run check、隔离 Swift 构建通过；27 组原生纯测试通过。最终移除实验路线后，NativeScrollAction 的纯机制测试再次通过，继续覆盖逐页重解析、途中目标变化、动作不确定和取消停止。

原生 GUI 模式：四方向、两页累加、禁用子锚点、半页、无分页按钮的另一滚动区和坐标输入通过。实际发送 8 次分页按钮动作、4 次滚轮；视口变化与还原、另一滚动区及 first responder/key/main 状态分别检查。

原件涉及 问题与实现、实际验证、系统文件面板对照、早期 LibreOffice 业务复测受阻原因、没有 scroll-area 父节点的滚动条（2026-09-27）。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/native-scroll-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d1b483424eb3b2d7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/native-scroll-acceptance.zh-CN.md)

[同月目录](INDEX.md)
