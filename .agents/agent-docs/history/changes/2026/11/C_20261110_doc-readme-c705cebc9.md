---
topics: ["window-observation"]
sources: ["cua-docs:evidence/sdk-rust-composite-layout-20261110/README.md"]
---

# 多窗口截图合成的确定性回放

研发或验收记录。日期 2026-11-10 采用来源文件或批次日期。

探针直接调用 SDK 的 InterfaceImagePipeline.run，生成固定原始 PNG、窗口关系和捕获凭据。使用实际会话窗口引用、图像注册、交付确认与坐标命中接口。运行在独立进程中，不启动驱动或应用。

replay.py 的 23 个场景在冻结树 670551a2f8d2799bdefa641d114563fd3ac493c3 自比一致，与合成迁移前的固定候选 ecbb6465d580a262e4b60568970070b07d8821a8 也一致。三份结果 SHA-256 均为 6dbf75081f2e4064ac7c739be15b55c7b430afea5b771fbcd49bf6c42b78d6f6。探针只规范化每个合成 PNG 的随机 canvas: UUID，先验证格式及正文与元数据引用的一致性。

原件 `cua-docs:evidence/sdk-rust-composite-layout-20261110/README.md`。 内容摘要 `3e1e8343a490042e`。

[同月目录](INDEX.md)
