---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/api/protocol.md", "document-revision:cf528abda65a75abfffbc1b11b1e288b47a513ca"]
---

# Python 与原生驱动：协议 6

研发或验收记录。日期 2026-11-02 采用Git 提交日期。

普通 Binding 有六个必填字段：

除 session 外均可为 null，但具体组合由操作种类严格约束。rootWindow 固定工作根，surface 是当前实际界面；node 绑定原生元素，capture 绑定截图坐标。token 不透明，不由模型或调用方凭名称、PID、数字编号自行拼造。独立启动使用 {session, application} 安装项绑定，只允许 launch。

## 机制与选择

native_value_replace 是 object 通道的全文属性替换，只接受 begin 中的 replace {text}；不能表示插入、粘贴或提交。它与原有独立 native_text_edit/object 不同：Python 先完成原控件及内部编辑器解析；macOS shared 中目标尚未处于前台且此对象合同已就绪、没有已就绪的键盘路线时，直接使用全文属性替换，不为后台按键额外准备焦点。exclusive 已协商资源合同时先按整个路线的资源层级筛选，普通编辑回调偏好仅在同层保留，不能为此越过可行的低层属性替换；未协商资源合同的前台／exclusive 路线保留原兼容顺序，shared 的后台例外仍如前述。

nativeKeyboardReplacementQualificationV1 单独协商有边界的原控件键盘全文替换资格。客户端仅在 exclusive、write／replace、明确 element 且无 capture 的 begin 附加 editingQualificationContract:"v1"；驱动必须在 begin 回显，资格由同一 operation 保存。未启用时不发送新字段，能力公告本身不启用合同；缺少或意外的 ACK 都是错误。

## 验证及边界

平台实现只声明其已提供能力；原生最终守卫始终必要，Python 查询与派发之间不是系统原子事务。Linux／Windows 当前按基础功能范围推进，已有分项实机证据，但不代表完整应用覆盖，见支持范围。

协议 3 原文、旧 TypeScript 声明与旧示例仅供历史对照。不要将 readApp、clickElement 等旧方法发给当前生产驱动。新增协议字段必须同步 Python 校验、实际平台声明、回执边界与合同测试，不能只改本文。

原件 `cua-programmatic-toolkit:docs/api/protocol.md`。 版本 `cf528abda65a75abfffbc1b11b1e288b47a513ca`。 内容摘要 `ee2b3e20ce61511b`。

[同月目录](INDEX.md)
