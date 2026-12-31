# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import TracebackType
from typing import Literal, NotRequired, Self, TypedDict, TypeVar, overload

from .frames.metadata import ImageMetadata as ImageMetadata
from .frames.output import ImageSpec as ImageSpec
from .frames.output import RenderedImage as RenderedImage

_AppT = TypeVar("_AppT", bound=App)

__all__ = [
    "ActionResult",
    "ActionImpact",
    "ActualInputImpact",
    "InputAttempt",
    "InputProgress",
    "InputEffect",
    "PreparationImpact",
    "App",
    "AppInfo",
    "Button",
    "ClickOption",
    "Computer",
    "ComputerUseError",
    "Direction",
    "DragFeedback",
    "DragGesture",
    "TouchGesture",
    "DragState",
    "Element",
    "Frame",
    "FrameStream",
    "ImageMetadata",
    "ImageSpec",
    "RenderedImage",
    "ElementMatch",
    "ElementPath",
    "ElementSelector",
    "ElementState",
    "Observation",
    "ObservationError",
    "Point",
    "Target",
    "TextPage",
    "View",
    "VisualElement",
    "VisualElementInfo",
    "VisualIndex",
    "VisualRef",
    "WindowCatalogue",
    "WindowChoice",
    "WindowInfo",
    "__version__",
]

Point = tuple[float, float]
View = Literal["tree", "image", "both"]
Direction = Literal["up", "down", "left", "right"]
Button = Literal["left", "right", "middle"]

@dataclass(frozen=True, kw_only=True)
class ClickOption:
    button: Button = "left"
    count: Literal[1, 2] = 1

@dataclass(frozen=True, kw_only=True)
class ElementState:
    toggle: Literal["on", "off", "mixed"] | None
    selected: bool | None
    enabled: bool | None
    focused: bool | None
    busy: bool | None
    expansion: Literal["expanded", "collapsed", "partial", "leaf"] | None


class ElementMatch(TypedDict, total=False):
    # Canonical role words: 'menuItem' and 'menu item' select the same role.
    role: str
    name: str
    identifier: str

@dataclass(frozen=True)
class VisualRef:
    """A frame-scoped reference returned in an observation's visual table."""
    ref: int

class VisualElementInfo:
    ref: int
    label: str
    rect: tuple[float, float, float, float]
    source: str
    confidence: float | None
    frame_id: str
    @property
    def center(self) -> tuple[float, float]: ...

class VisualIndex:
    frame_id: str
    elements: tuple[VisualElementInfo, ...]
    truncated: bool
    source: str  # "unavailable" if there was no OCR provider evidence.
    detail: str
    def element(self, ref: int) -> VisualElementInfo | None: ...

ElementPath = list[str | ElementMatch]
ElementSelector = int | str | ElementPath | VisualRef

class Computer:
    # 打印并返回指定主题的 SDK 指南。
    @staticmethod
    def document(topic: Literal["compile"]) -> str: ...
    def __init__(
        self, *, allow_global_input: bool = True, input_mode: Literal["default", "foreground"] = "default",
        app_provider: Callable[[str], type[App] | None] | None = None,
    ) -> None: ...
    def close(self) -> None: ...
    def __enter__(self) -> Computer: ...
    def __exit__(
        self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None
    ) -> None: ...
    # 打印并返回应用列表。
    def list_apps(self) -> list[AppInfo]: ...
    # 打印并返回指定应用的窗口目录。
    def list_windows(self, *, app_name: str) -> WindowCatalogue: ...
    # 等待标题匹配或窗口标题列表变化。超时返回最后一次查询的目录。
    def wait_for_window(self, *, app_name: str, title: str | None = None, timeout_ms: int = 3000) -> WindowCatalogue: ...
    # macOS 和 Windows 显式恢复并置前已观察的窗口，不点击窗口内容。需要全局输入授权。
    def show_window(self, *, window: int) -> ActionResult: ...
    @overload
    def app(self, selector: int | str, *, app_class: None = None) -> App: ...
    @overload
    def app(self, selector: int | str, *, app_class: type[_AppT]) -> _AppT: ...
    @overload
    def app(self, *, window_title: str, app_class: type[_AppT]) -> _AppT: ...
    @overload
    def app(self, *, window_title: str, app_class: None = None) -> App: ...
    # 自动展示桌面观察，tree 视图列出应用。桌面读取在所有 visual 模式下均跳过 OCR。
    def read(
        self, *, view: View = "both", full: bool = False, visual: Literal["auto", "always", "never"] = "never",
    ) -> Observation: ...

    # 所有截图取点均使用显示图片像素，左上角为原点，无需换算：
    # p = computer.point((x, y)); computer.click(target=p)。macOS 和 Windows 点击应用截图点或元素时会按需置前目标窗口。
    # 当前 macOS、Windows 和 X11/XTEST 驱动可以直接接收系统屏幕坐标。macOS 单位为 point。
    def point(self, at: Point) -> Target: ...
    def click(
        self,
        options: ClickOption | None = None,
        *,
        at: Point | Target | None = None,
        target: Element | Target | None = None,
    ) -> ActionResult: ...
    def scroll(
        self,
        direction: Direction,
        *,
        at: Point | Target | None = None,
        target: Element | Target | None = None,
        pages: float = 1,
    ) -> ActionResult: ...
    def drag(self, start: Point | Element | Target, end: Point | Element | Target) -> ActionResult: ...
    # 触屏设备。构建期间不派发输入。start 相当于手指 0 按下。
    def gesture(self, start: Point | Element | Target | None = None) -> TouchGesture: ...
    # 支持持按能力的桌面驱动：显式全局拖动。可 read/move_to；timeout 从按下起算，限 1..60 秒。
    def begin_drag(self, start: Point | Element | Target, *, timeout: float = 30) -> DragGesture: ...

    # macOS：向系统当前接收者输入，不选元素、不隐式 focus/replace，也不强制写后读取。
    def type_text(self, text: str) -> ActionResult: ...
    def press_key(self, key: str) -> ActionResult: ...
    # Computer.paste 支持 macOS/Windows；Linux 使用 App/Element.paste。
    def paste(self, text: str) -> ActionResult: ...
    # 开始桌面实时帧。region 是屏幕像素 (x, y, width, height)。latest() 只返回最新一帧。
    def watch(self, *, region: tuple[int, int, int, int] | None = None, fps: int = 60) -> FrameStream: ...

class Frame:
    @property
    def metadata(self) -> ImageMetadata: ...
    frame_id: str
    captured_at: float
    confirmed_at: float
    confirmed_monotonic: float | None
    captured_monotonic_ns: int | None
    confirmed_monotonic_ns: int | None
    read_started_monotonic_ns: int | None
    changed: bool
    kind: str
    window_id: int
    pid: int
    width: int
    height: int
    origin: tuple[float, float]
    scale: tuple[float, float]
    dirty: tuple[tuple[int, int, int, int], ...]
    pixels: bytes
    def screen_point(self, x: float, y: float) -> tuple[float, float]: ...
    def render(self, spec: ImageSpec) -> RenderedImage: ...

class FrameStream:
    def checkpoint(self) -> int: ...
    def latest(self, timeout: float = 1.0, *, confirmed_after: int | None = None) -> Frame: ...
    def wait_changed(self, *, after: str, timeout: float = 1.0) -> Frame | None: ...
    def close(self) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None
    ) -> None: ...

class TouchGesture:
    # 每个手指使用独立时间轴，duration 单位为秒。perform 一次性派发并自动抬起剩余手指。
    def finger(self, index: int) -> TouchGesture: ...
    def down(self, target: Point | Element | Target) -> TouchGesture: ...
    def move_to(self, target: Point | Element | Target, *, duration: float = 0.3) -> TouchGesture: ...
    def hold(self, duration: float) -> TouchGesture: ...
    def up(self) -> TouchGesture: ...
    def perform(self) -> ActionResult: ...

class DragGesture:
    # 由 Computer/App.begin_drag 创建；目标表示鼠标落点，不是控件最终位置。
    # App 创建的手势固定原窗口；move_and_observe 可省略 app/window。
    def move_to(self, target: Point | Element | Target) -> ActionResult: ...
    # 自动展示移动回执、观察和原生状态，并返回反馈对象。
    def move_and_observe(
        self, target: Point | Element | Target, *, app: App | None = None, window: int | None = None,
    ) -> DragFeedback: ...
    # 打印并返回采样时的手势状态。
    def status(self) -> DragState: ...
    def release(self) -> ActionResult: ...
    def __enter__(self) -> DragGesture: ...
    def __exit__(
        self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None
    ) -> None: ...

class DragState(TypedDict):
    gestureId: str
    scope: NotRequired[Literal["global", "app"] | None]
    releaseDispatch: NotRequired[Literal["dispatched", "notDispatched"] | None]
    state: Literal["holding", "released", "expired", "unknown"]
    remainingMs: int | None
    timeoutMs: int | None
    endReason: str | None
    position: Mapping[str, float] | None
    sampledAtUptimeMs: float

@dataclass(frozen=True)
class DragFeedback:
    action: ActionResult | None
    observation: Observation | None
    gesture: DragState | None
    observation_error: BaseException | None = None
    gesture_error: BaseException | None = None

class Target:
    # 不可变定位值，由 Element.target 或 Computer/App.point() 取得。
    # 输入通道由调用方法决定，窗口坐标始终绑定原截图。
    # 返回选点附近的 3 倍局部放大 PNG，准星和刻度对应原截图坐标。MCP 自动展示。
    def preview(self) -> bytearray: ...
    def at(self, point: Point) -> Target: ...

class App:
    @classmethod
    def from_app(cls, app: App) -> Self: ...
    # (x, y) 是图上看到的像素；SDK 负责缩放和窗口偏移，随后 app.click(at=p)。
    def point(self, at: Point, *, window: int | None = None) -> Target: ...
    # 正常请求关闭指定窗口，不自动确认保存、丢弃或关闭其他窗口。
    def close_window(self, window: int) -> ActionResult: ...
    def reopen(self) -> ActionResult: ...
    # 应用范围；window= 可选地限定本次调用，同一应用共用元素编号。
    def element(
        self, target: ElementSelector, *, timeout_ms: int = 3000, window: int | None = None, fresh: bool = False
    ) -> Element | VisualElement: ...
    # 自动展示当前应用或窗口的观察。前台模式显式传 False 时只采样，不拉起应用或提升窗口。
    def read(
        self, *, view: View = "tree", full: bool = False, menu_path: list[str] | None = None,
        allow_foreground: bool | None = None, window: int | None = None,
        visual: Literal["auto", "always", "never"] = "never",
    ) -> Observation: ...

    # 位置来自指定窗口最近交付的截图，或 App 最近交付的截图，可包含相关弹窗。
    # observe=False 仅跳过成功后的自动观察。需要自行核验操作效果。
    def click(
        self, options: ClickOption | None = None, *, at: Point | Target,
        window: int | None = None, force_pointer: bool = False, observe: bool = True,
    ) -> ActionResult: ...
    def scroll(self, direction: Direction, *, at: Point | Target, pages: float = 1, window: int | None = None) -> ActionResult: ...
    def drag(
        self, start: Point | Element | Target, end: Point | Element | Target, *, window: int | None = None,
    ) -> ActionResult: ...
    # 触屏设备。构建期间不派发输入。start 相当于手指 0 按下。
    def gesture(self, start: Point | Element | Target | None = None) -> TouchGesture: ...
    # 驱动支持时定向持按；不回退全局输入，不改变系统全局按钮状态。
    def begin_drag(
        self, start: Point | Element | Target, *, window: int | None = None, timeout: float = 30,
    ) -> DragGesture: ...
    # 定向拖动的 dispatched 仅证明派发；需观察控件实际位置/值。

    # 省略 window 使用最近明确交付的输入上下文；提供 window 则固定接收窗口。
    # 后端准备该目标的接收链，不因执行瞬间焦点变化改选窗口。
    def type_text(self, text: str, *, window: int | None = None) -> ActionResult: ...
    def paste(self, text: str, *, window: int | None = None) -> ActionResult: ...
    def press_key(self, key: str, *, window: int | None = None, at: Point | Target | None = None) -> ActionResult: ...
    # 开始该应用的实时帧。window 使用已观察窗口的编号；region 相对该窗口或应用画面。
    def watch(
        self, *, window: int | None = None, region: tuple[int, int, int, int] | None = None, fps: int = 60,
        require_exact: bool = False,
    ) -> FrameStream: ...

class Element:
    # Frozen provider state from this capture. None means unknown. No new UI query.
    def state_in(self, observation: Observation) -> ElementState: ...
    @property
    def target(self) -> Target: ...
    def read(
        self, *, cursor: str | None = None, until_text: str | None = None, timeout_ms: int | None = None
    ) -> Observation: ...
    def read_text(self, *, cursor: str | None = None, length: int = 4096) -> TextPage: ...

    # 操作这个控件；不转发给碰巧获得焦点的另一个控件。
    def click(self, options: ClickOption | None = None, *, observe: bool = True) -> ActionResult: ...
    def activate(self, *, observe: bool = True, pointer_first: bool = False) -> ActionResult: ...
    def scroll(self, direction: Direction, *, pages: float = 1) -> ActionResult: ...

    # SDK 准备具体控件；replace=True 表达全文替换。
    def select_text(self, text: str, *, expected_value: str, observe: bool = True) -> ActionResult: ...
    def type_text(self, text: str, *, replace: bool = False) -> ActionResult: ...
    def paste(self, text: str) -> ActionResult: ...
    def press_key(self, key: str) -> ActionResult: ...

    # SDK 自动完成普通输入所需的焦点准备。
    def focus(self) -> ActionResult: ...
    def open_menu(self) -> ActionResult: ...
    def perform_action(self, action: str) -> ActionResult: ...

class VisualElement:
    """A pointer-addressable region from `App.read(visual=...)`."""
    @property
    def ref(self) -> int: ...
    @property
    def label(self) -> str: ...
    @property
    def rect(self) -> tuple[float, float, float, float]: ...
    @property
    def confidence(self) -> float | None: ...
    @property
    def target(self) -> Target: ...
    def click(self, options: ClickOption | None = None) -> ActionResult: ...
    def scroll(self, direction: Direction, *, pages: float = 1) -> ActionResult: ...
    # 打印并返回该区域识别到的文字。
    def read_text(self, *, length: int = 4096) -> TextPage: ...
    # 视觉引用只有指针语义；键盘输入需要先点击并升级到 AX 接收者。

# 以下是只读返回数据，不是模型需要创建的操作对象。
class Observation:
    # 原始 native/AX 详情的几何保留其声明的 screen/AX 坐标系，不等同截图像素。
    # 打印并返回这一观察的详情页，后续游标随页展示。
    def read_details(
        self, *, element: int | None = None, cursor: str | None = None, length: int = 4096
    ) -> TextPage: ...
    text: str
    screenshot: bytearray | None
    source_screenshot: bytearray | None
    @property
    def screenshot_metadata(self) -> ImageMetadata | None: ...
    preparation: Mapping[str, object] | None
    visual: VisualIndex | None

class AppInfo:
    visible_window_count: int | None  # None when unavailable.
    window_titles: tuple[str, ...]  # Up to two short titles from visible windows.
    id: int
    display_name: str
    is_running: bool
    identifier: str | None
    aliases: tuple[str, ...]

class WindowChoice:
    app_id: int
    window_ref: int
    title: str | None
    app_is_foreground: bool | None

class WindowCatalogue:
    windows: tuple[WindowChoice, ...]
    stop_reasons: tuple[str, ...]

class WindowInfo:
    id: int
    title: str

class _ActionReceipt:
    target: str
    intent: str | None
    status: Literal["dispatched", "verified"]
    detail: str
    impact: ActionImpact | None

class ActionResult(_ActionReceipt):
    observation: Observation | None
    observation_status: Literal["available", "partial", "unavailable", "not_requested"]
    observation_error: ObservationError | None
    window_lifecycle: Literal["observed", "closed", "unknown", "not_applicable"]
    choices: tuple[WindowInfo, ...]

class PreparationImpact:
    mouse: Literal["yes", "no", "unknown"]
    keyboard: Literal["yes", "no", "unknown"]
    activation: Literal["yes", "no", "unknown"]
    clipboard: Literal["yes", "no", "unknown"]

class InputEffect:
    stage: Literal["preparation", "input", "cleanup"]
    device: Literal["mouse", "keyboard", "focus", "element", "clipboard", "application"]
    transport: Literal["globalHID", "process", "accessibility", "activation", "windowServer", "clipboard", "launch"]
    mechanism: str
    state: Literal["invoked", "possible", "notInvoked"]

class ActualInputImpact:
    coverage: Literal["complete", "partial"]
    effects: tuple[InputEffect, ...]
    foreground_changed: Literal["yes", "no", "unknown"]
    desktop_changes: Mapping[str, Literal["yes", "no", "unknown"]] | None
    clipboard_restoration: Literal["notUsed", "restored", "ownershipLost", "failed", "unknown"]
    foreground_restoration: Literal[
        "notUsed", "notNeeded", "restored", "ownershipLost", "retained", "unavailable", "failed", "unknown"
    ]
    omitted_effects: int
    # Additional observations are present on negotiated Windows receipts.
    observations: tuple[Mapping[str, object], ...]
    revocation_reason: str | None
    clipboard_progress: tuple[Mapping[str, object], ...]
    system_input: tuple[Mapping[str, object], ...]

class InputProgress:
    unit: Literal["utf16", "keyEvent", "command"]
    planned: int
    accepted_at_least: int
    confirmed_at_least: int
    more_may_have_run: bool
    stop_reason: Literal[
        "userTakeover", "recipientChanged", "cancelled", "deadline", "transport", "observation", "unavailable", "cleanup"
    ] | None
    held: tuple[Literal["key"], ...]

class InputAttempt:
    route: str
    declared_global_input: Literal["yes", "no", "unknown"]
    preparation_potential: PreparationImpact | None
    foreground_requested: bool
    preparation_only: bool
    preparation: tuple[str, ...] | None
    dispatch: Literal["notDispatched", "dispatched", "partial", "unknown"]
    cleanup: Literal["complete", "failed", "unknown"]
    actual: ActualInputImpact | None
    mechanism_family: str | None
    input_progress: InputProgress | None
    transport: Mapping[str, object]

class ActionImpact:
    global_input_allowed: bool
    attempts: tuple[InputAttempt, ...]
    decisions: tuple[Mapping[str, object], ...]

class ObservationError:
    code: str
    detail: str
    session_usable: bool

class TextPage:
    text: str
    total: int
    next: str | None

class ComputerUseError(Exception):
    code: str
    effect: Literal["none", "possible", "partial"]
    target: str
    detail: str
    impact: ActionImpact | None
    action_receipt: _ActionReceipt | None
    scope_cleanup: Literal["unknown"] | None
    observation: Observation | None
    observation_status: Literal["available", "partial", "unavailable", "not_requested"]
    observation_error: ObservationError | None
    window_lifecycle: Literal["observed", "closed", "unknown", "not_applicable"]
    choices: tuple[WindowInfo, ...]

__version__: str
