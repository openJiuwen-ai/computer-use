---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CHROME-OBSERVE-BOOKMARK-EDITOR-01-folder-name-reference.md"]
---

# CHROME-OBSERVE-BOOKMARK-EDITOR-01：书签文件夹名编辑器未提供输入引用

原始问题快照 `CHROME-OBSERVE-BOOKMARK-EDITOR-01-folder-name-reference`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

014同次原sheet/main局部均未见独立名称编辑器。原row t326为AXRow/New folder/Value空，Children关系完整且AXUIElementGetAttributeValueCount确认total0；sheet只有已有书签名和URL两文本框，不能归为已采编辑器被压缩消隐。约12秒后的015输入前，QUERY登记另一个树外focus t328，但没有其role/value读取；它不能证明014时编辑器身份，也不能据此断言provider没有AX接口。

当前采集只将focus用于窗口发现，尚需一次匹配当前版的只读对照，区分树外focus对象、Children API冲突和状态变化。调查未修改源码；最小QUERY合同明确列出现有current_receiver端口的focus-intent资源lease要求，尚未执行，不把write-mode lease描述为read-mode调用。


## 定位或复核

候选 a5445373、等树 Stage 1a7e2407、标准签名驱动 eeaf6fbc 已完成 Root 离线回归（4180 passed、142 optional skips、13970 subtests，以及文档／架构检查）。2026-11-01T17:21:13.027775Z 开始实机验证，002 普通 App.read 最终报 inspect: driver observation: invalid property state or payload，未取得公开编辑器引用，未发送 Element.typeText；不能记作元素输入失败或修复通过。

同一读取早先 inspect14（focusedElement=true）成功返回26节点，inspect21（无该flag）成功返回24节点，最终 scope0/t1 的 inspect27 报错且没有 result DTO；现有证据不能指定哪个属性或对象畸形。003 随后的只读探查报 session retired，其原因仍与原错误分开分析。


来源 `cua_issues:historical/source-records/cua-dataset/CHROME-OBSERVE-BOOKMARK-EDITOR-01-folder-name-reference.md`。

[同月目录](INDEX.md)
