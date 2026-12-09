---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0824_cua-0452-d16-044-3d-background-rotation"]
sources: ["cua_issues:issues/CUA-0452/issue.md#L42", "cua_issues:issues/CUA-0452/issue.md#L76"]
---

# [macOS] Fiji 3D Viewer 接受定向拖动后画布没有旋转 · 调查与处置补记

原卡 `CUA-0452` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为3D 画布定向拖动。 优先级待证。

宏正对照已经生成可用体渲染。定向拖动的业务结果画布改变量为 0。真实全局拖动后有 38,754 像素改变，原 16 位输入不变。

当前证据只能确认路径差异。未在按下、拖动、松开逐包记录 Java3D 或 AWT 实际接收控件，也未在同一路线只改变前后台。

原件 `cua_issues:issues/CUA-0452/issue.md#L42`。

## 同一画布的原生按键状态对照

按原卡更新日编目，段落未给出独立日期。

同版 Fiji 2.14.0、原体数据、同一 Java3D 实例和相同画布起止点。连续两种定向模式在后台与真实前台都向 ij3d.ImageCanvas3D 送到一次按下、逐步拖动和松开。Java 拖动事件 getModifiersEx 始终为零。最初看到的 6,203 个像素变化来自选中对象后的红色边框，灰度体像素变化为零。将隔离 Viewer 放在实测无遮挡的屏幕区域后，真实前台 Computer.drag 在同一接收者记录到 BUTTON1_DOWN_MASK（1024），同一灰度体内 31,485 个像素实际变化。插件 shouldRotate 由原生按钮状态决定。原 16 位 TIFF 摘要始终一致。

此 Java 控件对实际系统鼠标按住状态有依赖，窗口定向传输无法取得这一状态。原助记路径只需对准实际可接收的同一画布，做一次显式全局拖动再查看体渲染角度。无效定向拖动有可能先选中对象，验收按灰度体旋转检查。 ImageJ 画布事件接口 实机证据

原件 `cua_issues:issues/CUA-0452/issue.md#L76`。

[原记录 · \[macOS\] Fiji 3D Viewer 接受定向拖动后画布没有旋转](I_20261208_0824_cua-0452-d16-044-3d-background-rotation.md) · [同月目录](INDEX.md)
