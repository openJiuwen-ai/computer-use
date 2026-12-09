---
topics: ["verification"]
sources: ["cua-docs:evidence/sdk-rust-connection-state-20261110/README.zh-CN.md"]
---

# Rust SDK 连接状态与保留会话等价验证

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

冻结基线为 Git tree 670551a2f8d2799bdefa641d114563fd3ac493c3。冻结版和候选版各从自己的固定源码目录导入 SDK，使用同一 Python 3.11.16 与实际的协议 v6 测试子进程。该切片未操作真实桌面。

连接协商后，每一代进程只构造一次 Python 协商字段。connect 和 protocol_hello 各交付自己的外层字典，会话字符串、平台、能力元组与超时字段沿用冻结版的同代对象共享。每次读取 capabilities 和 session_identity 仍各自构造新的外层集合或元组。退役后清空已发布状态，旧代诊断不能借用新代协商字段。

## 验证及边界

专门回放覆盖比较回调的常规返回、拒绝、重入关闭和保留身份改写。内部调用者若传入自定义对象，并在冻结版进入 _connect 后的第三次请求检查中抛异常，冻结版会经过旧连接建立异常处理器。Rust 在同一宿主任务的准备阶段完成这几次自定义比较，该异常的关闭时机和包装未在本切片固定。SDK 正常生成的身份为两个内建标量组成的元组，无法通过其比较触发这条边界。这里也没有单独测量 getter 缓存的端到端耗时。

4e6f212a33b1128245276dd191566c7b4d3bc42e · 定向单测、21 个 transport 生命周期／请求场景 · 296 项通过，三组 transport 逐项一致

原件涉及 行为与实现、验证范围。

原件 `cua-docs:evidence/sdk-rust-connection-state-20261110/README.zh-CN.md`。 内容摘要 `4d6ea79f0487ede8`。

[同月目录](INDEX.md)
