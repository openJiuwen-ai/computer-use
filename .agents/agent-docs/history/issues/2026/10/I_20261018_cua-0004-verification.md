---
topics: ["window-observation", "build-runtime"]
relations:
  verifies: ["I_20261017_cua-0004-fca0e3b4f"]
sources: ["cua_issues:windows/issues/CUA-0004/verification.md"]
---

# [Windows] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭 · 复验

CUA-0004 的复验。编目日期 2026-10-18 采用来源登记日期。

同一冻结 C6、同一会话自验授权。源码 272 文件及驱动 SHA 重新核对，标准新 MCP 内实际 128 个模块均来自仓库并逐一匹配。直接读取现有 cua_issues 文件夹，右键当前观察到的 README。父 App 列出两个归属该目录窗口的独立菜单；显式绑定正文菜单，读取完整树与 527×790 图像，菜单保持打开。当前图中“属性”的鼠标点击最终实际打开 README 属性，739×920 图像已查看；旧菜单 App 明确拒绝 missing fixed working window，没有改绑。显式选择新观察到的属性窗口，再用观察到的“取消”原生动作关闭，原 Explorer App 读回同一目录。

完整失败历史保留：003 文件显示名/角色拼写错误、004 角色仍错误，均在输入前拒绝；之后改用已观察引用，实际打开菜单。007 的当前菜单点被屏幕键盘覆盖，原生命中为 OSK，正确未派发请求输入，但错误写成非激活窗口前台问题；已单列 CUA-0014。通过 SDK 对已观察 OSK 执行 Window.Close 后，独立原生命中变回菜单，证实遮挡已移除。011 在同一次调用内请求尚未交付的新图坐标，被图像保护拒绝；012 使用已返回图像后实际鼠标点击成功。未重放不确定输入。013 只捕获预期的旧菜单拒绝，随后关闭属性。

本次真实 Explorer 为一条回归链。结合此前三个新原生进程及三个执行环境的原条件验收、旧引用负例、模态与恢复，CUA-0004 的关闭条件已满足，结论 fixed，fixed_version=C6-source-20261018。全部图像已人工于本会话查看。UAC 人工确认发生在本批之前，不计为 GameInput 自动恢复；不据本项关闭宣称整体 GA。Explorer 证据与原始错误索引。

来源 `cua_issues:windows/issues/CUA-0004/verification.md`。

[复验对象 · \[Windows\] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭](I_20261017_cua-0004-fca0e3b4f.md) · [同月目录](INDEX.md)
