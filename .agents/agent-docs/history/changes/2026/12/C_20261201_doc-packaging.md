---
topics: ["build-runtime"]
sources: ["computer-use:PACKAGING.md@45fa55c43984", "document-revision:45fa55c439847fc1ebbccefef9a670ab7823c647"]
---

# 开发打包

研发或验收记录。日期 2026-12-01 采用Git 提交日期。

从源码生成、安装和验证单个平台的 wheel，请按源码构建指南操作。若还需生成源码发行包（sdist），在该指南第 2 步的最后一条命令中省略 --wheel。

正式发布使用经过校验的驱动和 Rust 制品。wheel 包含对应 Python ABI 的无障碍读取扩展，为不同平台或 Python 小版本分别出包。

原件涉及 macOS 官方发布签名。

原件 `computer-use:PACKAGING.md@45fa55c43984`。 版本 `45fa55c439847fc1ebbccefef9a670ab7823c647`。 内容摘要 `0a348019df29f1ab`。

[查阅来源文件](https://gitcode.com/openJiuwen/computer-use/blob/45fa55c439847fc1ebbccefef9a670ab7823c647/PACKAGING.md)

[同月目录](INDEX.md)
