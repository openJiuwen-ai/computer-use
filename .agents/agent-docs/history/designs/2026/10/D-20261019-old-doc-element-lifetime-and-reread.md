---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/proposals/v6/element-lifetime-and-reread.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v6 待优化：元素引用复用与不必要的重新读取

设计或调查。日期 2026-10-19 采用来源标明的日期。

用户在过往任务中反复观察到以下流程：

这些场景中，经常没有观察到对话框关闭、应用或驱动重启等明显的目标销毁事件。不能把此类现象默认解释为“控件已销毁，所以必须重读”，也不能仅因为错误建议 read，就认定模型缺少下一步操作所需的界面信息。

## 机制与选择

这里的“持久”指跨工具调用保留，不表示进程重启后仍有效，也不保证第三方应用永不重建对象。下表是本项目源码事实，不是操作系统对永久有效引用的保证。

公共 Python · Element 保存固定绑定；App 保存已发布引用。普通动作使用绑定发起执行，不必由模型重新查询名称 · Element、NativeController

## 验证及边界

先用不依赖应用名的最小场景验证机制，再回到历史应用操作链。以下是待实施要求，不是已有通过记录。

首次观察后，对同一输入框替换文字、按键、继续输入 · 目标和范围仍有效时，可连续使用原 Element，无须在每两步之间公开 read；最后显式观察确认效果

原件 `cua-programmatic-toolkit:docs/proposals/v6/element-lifetime-and-reread.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `32021bb11912c61e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/v6/element-lifetime-and-reread.zh-CN.md)

[同月目录](INDEX.md)
