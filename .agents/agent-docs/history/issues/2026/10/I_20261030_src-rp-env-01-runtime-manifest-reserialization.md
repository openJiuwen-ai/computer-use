---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RP-ENV-01-runtime-manifest-reserialization.md"]
---

# RP-ENV-01：运行清单副本重序列化使字节摘要与批准值不一致

原始问题快照 `RP-ENV-01-runtime-manifest-reserialization`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

当前记录：环境材料复制偏差已在 GUI 输入前纠正，交 root 审阅最终状态；SDK/driver 内容没有变化。

RP-QGIS-01 初次只读核对发现 run/runtime.json 的字节 SHA256 为 490a62c6e35f3305e402d4ab57bd265764b23c8ffa9a86cd9298f55377ef6fb3，而 root 批准的权威清单为 2fbcbaab3b90762a5ed74918cb4fd1b2ba949df5a91e3dc595258ea745c2f9a5。commit8137d9cf、driver593b887c、3104files相同。修复者先只读核对，没有发送 GUI 输入。


来源 `cua_issues:historical/source-records/cua-dataset/RP-ENV-01-runtime-manifest-reserialization.md`。

[同月目录](INDEX.md)
