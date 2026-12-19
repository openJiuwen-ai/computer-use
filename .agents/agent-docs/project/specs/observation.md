# 观察、身份与交付

应用、目录中的窗口、从树中公布的元素和截图点分别带有自己的范围。应用级读取可扩大观察范围。旧元素引用继续指向原来的对象；窗口重排或同名控件出现后，应以身份与生命期判断。编号是本次面向调用方的地址，压缩文本时保留其对应的真实对象。[窗口生命期](../../../../computer_use_engine/session/interfaces.py) · [编号](../../../../computer_use_engine/interaction/read/numbering/)

1. **采集。** 窗口目录、无障碍树、文字和图像各有来源与预算。局部查询慢、AX 子树为空或暂缺部分属性，只影响相应组件。已有截图和可用窗口仍能继续交付。[采集](../../../../computer_use_engine/interaction/read/acquisition/) · [窗口视图](../../../../computer_use_engine/interaction/read/views/)
2. **表示。** Rust 阅读组件与呈现层处理重复、布局和文字，保留动作归属及当前编号。读者必须能分清相邻控件、图片坐标系和可继续读取的内容。[阅读组件](../../../../computer_use_engine/interaction/read/accessibility/) · [呈现](../../../../computer_use_engine/interaction/read/presentation/)
3. **交付。** 从实际宿主检查完整读取、差量、续读和多窗口弹层。写后回读属于另一个观察阶段，一次附带读取失败要保留先前派发进度。读取系统属性也可能改变界面，检查时机和范围。[交付](../../../../computer_use_engine/interaction/read/delivery/) · [写后观察](../../../../computer_use_engine/interaction/write/request/observation.py)

验收可从“同一应用主窗口和弹窗”“局部树不可读但截图可用”“输入后观察改变选区”三类原始条件开始。目标是在调用方确认绑定、范围、缺口和可用内容。[返回契约目录](INDEX.md)
