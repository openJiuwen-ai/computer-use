---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/api/protocol.md@012b31ffb6ed", "document-revision:012b31ffb6ed57b741c10761f2855d14708efa6c"]
---

# Python 与原生驱动：协议 6

研发或验收记录。日期 2026-10-30 采用Git 提交日期。

普通 Binding 有六个必填字段：

除 session 外均可为 null，但具体组合由操作种类严格约束。rootWindow 固定工作根，surface 是当前实际界面；node 绑定原生元素，capture 绑定截图坐标。token 不透明，不由模型或调用方凭名称、PID、数字编号自行拼造。独立启动使用 {session, application} 安装项绑定，只允许 launch。

## 机制与选择

native_value_replace 是 object 通道的全文属性替换，只接受 begin 中的 replace {text}；不能表示插入、粘贴或提交。它与原有独立 native_text_edit/object 不同：Python 先完成原控件及内部编辑器解析；macOS shared 中目标尚未处于前台且此对象合同已就绪、没有已就绪的键盘路线时，直接使用全文属性替换，不为后台按键额外准备焦点。目标已在前台或 exclusive 时继续优先普通编辑及后台准备，再在请求文字尚未派发时选用属性替换，顺序早于前台辅助。当前只有 macOS 的受限标量控件声明此原语；既有独立对象编辑及其他系统路线不变。

Windows 的 nativeScrollPattern 表示指定元素可通过 UIA ScrollPattern 声明 native_scroll 对象原语；与需要 Python 解析页按钮的 nativeScroll 分别协商，不授权 scrollPage actuator。整数页使用 LargeIncrement／LargeDecrement，小数页按 provider 的 Percent／ViewSize 换算；每页前复核同一元素、窗口、祖先约束和轴能力。多页中途失败保留 partial／unknown，不重放、不换祖先或鼠标路线。该对象原语不请求前台准备，但 UIA／应用可能自行激活目标窗口；派发成功仍需显式读取验证。

## 验证及边界

平台实现只声明其已提供能力；原生最终守卫始终必要，Python 查询与派发之间不是系统原子事务。Linux／Windows 当前按基础功能范围推进，已有分项实机证据，但不代表完整应用覆盖，见支持范围。

协议 3 原文、旧 TypeScript 声明与旧示例仅供历史对照。不要将 readApp、clickElement 等旧方法发给当前生产驱动。新增协议字段必须同步 Python 校验、实际平台声明、回执边界与合同测试，不能只改本文。

原件 `cua-programmatic-toolkit:docs/api/protocol.md@012b31ffb6ed`。 版本 `012b31ffb6ed57b741c10761f2855d14708efa6c`。 内容摘要 `16802cb7ec1d1bea`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/012b31ffb6ed57b741c10761f2855d14708efa6c/docs/api/protocol.md)

[同月目录](INDEX.md)
