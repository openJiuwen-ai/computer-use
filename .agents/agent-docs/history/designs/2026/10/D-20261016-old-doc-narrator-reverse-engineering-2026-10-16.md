---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-engineering-2026-10-16.zh-CN.md", "document-revision:9133f9270670e86e7d4e5df0f69547b68e7c81c8"]
---

# [Windows] Windows 讲述人：REA 分工逆向与读取方案依据

设计或调查。日期 2026-10-16 采用来源标明的日期。

2026-10-16。本次按用户要求，由三个子代理分别检查讲述人的对象导航、文本范围与模板、事件与缓存；主代理管理共享 REA 后端、核对证据并整理对本项目的影响。范围是本机已安装组件的只读静态逆向，不包含讲述人运行跟踪、业务界面实测或生产读取代码修改。

对象与导航 · 哪些元素被跳过；导航是否只依赖 Control／Content 标志；上下文如何影响遍历 · 树与导航

## 机制与选择

上述函数证据已补入已有差距与实施方案。实施顺序继续以本项目已经复现的问题为先：

## 验证及边界

本地 .artifacts/rea-narrator-20261016/README.md 说明目录结构与复现边界。targets/ 保存目标与符号身份，tree/、text/、events/ 保存定位脚本、ABI 契约、原始响应和交叉检查。text/hub-calls/ / 按请求保存参数、响应及状态，失败会话保留在原目录。专题结论区分文件事实、反编译推导、工程建议与待验证假设。

共享会话已导出 evidence-bundle.json：32 条 Evidence、14,381,161 bytes，SHA-256 为 54a32227ee4b70f97cfeb137997b1b97386d102ae0e24651ebb1b70ce3527758。verify_evidence.py／evidence-index.json 核对目标哈希一致、记录 ID 唯一，以及本总记录中完整 Evidence 引用都存在于该包；这属于证据完整性核对，不是界面效果测试。树资源等独立 CLI 会话的 REA 回执另保存在各专题目录，没有混称为共享会话的函数记录。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-narrator-reverse-engineering-2026-10-16.zh-CN.md`。 版本 `9133f9270670e86e7d4e5df0f69547b68e7c81c8`。 内容摘要 `8de1469118ca141e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9133f9270670e86e7d4e5df0f69547b68e7c81c8/docs/research/observation/windows-narrator-reverse-engineering-2026-10-16.zh-CN.md)

[同月目录](INDEX.md)
