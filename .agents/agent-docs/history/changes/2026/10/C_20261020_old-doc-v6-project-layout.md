---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/status/v6-project-layout.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 项目级目录重构

研发或验收记录。日期 2026-10-20 采用来源标明的日期。

日期：2026-10-20。范围：项目组件归属、导入与打包路径、启动入口及资源定位；SDK 内部 Pipeline／Pass、公开 API 和原生协议 5 保持不变。具体阶段合同见Pipeline 维护边界。

src/ 是安装后 computer_use 的包根，不要求导入 src；公开导入仍为 from computer_use import Computer。外围组件使用独立包名，避免 mcp 等目录名与第三方依赖冲突。驱动虽在 src 内，仍是独立原生进程及源集，Linux 的 computer_use_linux 不会被当作公共 SDK 的子包发现。

## 验证及边界

本轮验证需分别覆盖：旧新公开签名与行为回归、Pipeline／Pass 架构边界、Skill 同步及文档链接、源码命令入口、三端构建路径、sdist/wheel 的资源和包清单，以及独立安装后的 MCP／工具启动。测试通过不能扩展平台和实际应用的 GA 支持范围。

源码基线为 f4d408ca。重构后的实测结果：

原件涉及 目录与依赖、入口与数据保留、验证证据。

原件 `cua-programmatic-toolkit:docs/status/v6-project-layout.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d7486b70225e8622`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/status/v6-project-layout.zh-CN.md)

[同月目录](INDEX.md)
