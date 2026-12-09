# [Linux] AT-SPI 动作与桌面输入

Linux 的点击执行器可以按已选合同调用 AT-SPI 对象动作，或准备桌面指针并派发按下、松开。对象动作是否可用、原目标是否仍在、指针点是否实际暴露及桌面输入许可分别由使用它们的机制判断。[点击主干](../../../../os_adapter/linux/src/computer_use_linux/control/click/pipeline.py)

已选页面的对象动作被提供者撤回时，先核对这一轮是否已派发、原目标是否仍可寻址、当前合同还有哪些候选。已经按下或结果未知时须保留进度。对指针路线，应使用当前目标位置、遮挡和真实接收证据，同时检查释放和清理。[恢复回归](../../../../tests/regression/background/test_linux_click_continuation.py) · [几何回归](../../../../tests/regression/background/test_linux_click_hit_geometry.py) · [真实桌面夹具](../../../../tests/manual/linux_click_recovery.py)

[输入契约](../specs/input.md) · [返回模块目录](INDEX.md)
