---
topics: ["window-observation"]
relations:
  follows: ["I_20261019_cua-0019"]
sources: ["cua_issues:windows/issues/CUA-0019/diagnosis.md"]
---

# [Windows] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡 · 定位

CUA-0019 的定位。编目日期 2026-10-19 采用来源标明的日期。

2026-10-19，Asia/Shanghai。候选 C12-native-line-reading-20261019，驱动SHA-256 e17fc47e98c02071b68b06301e78cf01ab595d57d13b37989f75039b10bead5c。本轮产品源码未改，原故障来自标准源码MCP，不是安装插件或Codex重启后的假设。

WPS确认框的原生窗口已在观察目录中成为窗口8“提示”，modal=true、owner=窗口5；App仍固定在原工作根7，当前surface为先前登录窗口5。

父窗UIA树包含707“提示”模态及715“暂不登录”。随后715.click在派发前被拒，effect=none。

来源 `cua_issues:windows/issues/CUA-0019/diagnosis.md`。

[原记录 · \[Windows\] 父窗观察中已读到的原生模态内按钮仍被按父窗判定为受模态阻挡](I_20261019_cua-0019.md) · [同月目录](INDEX.md)
