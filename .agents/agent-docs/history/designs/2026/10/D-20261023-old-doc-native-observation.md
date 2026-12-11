---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/native-observation.zh-CN.md", "document-revision:4f26870280ff868a0731fa25ff46c1d9bdd0d2a5"]
---

# NativeObservation：统一原生无障碍图

设计或调查。日期 2026-10-23 采用来源标明的日期。

以清晰的图模型完整保留已取得的原生无障碍信息，并如实表达未读取、失败及部分结果。 公共 Python 在此基础上解释、组织和压缩，原始图保持只读。

类定义表达内存中的数据关系。JSON、CBOR 或其他编码仅是同一对象图的序列化方式；消息版本、请求 ID、超时预算、操作绑定和重试状态由通信／采集层管理。

## 机制与选择

值：大整数、特殊浮点、UTF-16、native null / sentinel、未知 enum / bit、几何、范围、复杂键、富文本和嵌套引用往返保真。

图：共享节点、循环、重复目标、范围外引用、空根、未展开节点和资源节点保持身份，Parent / Children 不一致不修正。

原件 `cua-programmatic-toolkit:docs/proposals/v6/native-observation.zh-CN.md`。 版本 `4f26870280ff868a0731fa25ff46c1d9bdd0d2a5`。 内容摘要 `c81f02dd78bbc62d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/4f26870280ff868a0731fa25ff46c1d9bdd0d2a5/docs/proposals/v6/native-observation.zh-CN.md)

[同月目录](INDEX.md)
