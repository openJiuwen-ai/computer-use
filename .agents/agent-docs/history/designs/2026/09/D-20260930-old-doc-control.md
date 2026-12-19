---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/architecture/control.md", "document-revision:5697d0b27424371373f5314eb13004e01a7ada2a"]
---

# 操作执行

设计或调查。日期 2026-09-30 采用Git 提交日期。

模型表达“点击这个控件”“替换这个输入框”“按回车”；后端负责系统目标准备。公开操作含义见 Agent API，本页说明当前实现分工，不增加接口或路线。

SDK 校验参数、对象所属连接和已观察的目标，将元素数字引用转换为原生不透明绑定。图片坐标需通过对应截图的交付与有效性检查。

## 验证及边界

默认 shared 使用可确认的定向路线，不等于独立桌面。宿主显式启用前台辅助才可取得真实焦点；操作结束、失败或取消时均不自动切回原应用或窗口；exclusive 允许正常桌面输入。后端不自行切换模式。paste 使用共享剪贴板并有条件恢复，typeText 不自动降级为粘贴。

前台辅助是后台准备不可用时的兜底。键盘、控件焦点、鼠标和菜单先走后台路线；目标原本已在前台时可沿用其同一窗口的接收状态。ForegroundAssist 记录请求是否已经派发请求的输入：只有准备阶段的 input_unavailable、尚未派发时，才允许取得前台并重新准备；已校验的编辑器聚焦点击属于准备步骤，用户请求的点击则属于派发。其他错误和可能已生效的请求不重放。应用自行激活也不会触发自动切回。原生动作不因宿主开启辅助就统一升级为前台。

原件 `cua-programmatic-toolkit:docs/architecture/control.md`。 版本 `5697d0b27424371373f5314eb13004e01a7ada2a`。 内容摘要 `444c1aa8fc45fd16`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5697d0b27424371373f5314eb13004e01a7ada2a/docs/architecture/control.md)

[同月目录](INDEX.md)
