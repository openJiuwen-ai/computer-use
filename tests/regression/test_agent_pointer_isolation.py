# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The pointer is a consumer. It must not be in the path of a request, capture or input lease."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "os_adapter"
MAC = ROOT / "macos/Sources"
WINDOWS = ROOT / "windows/Sources"
LINUX = ROOT / "linux/src/computer_use_linux"


def test_feedback_has_no_round_trip_or_driver_protocol_frames():
    # A busy renderer previously competed with input on the protocol stdout lock.
    for file in ("Driver.cs", "NativeIsolatedRuntime.cs", "Program.cs"):
        code = (WINDOWS / "Runtime" / file).read_text(encoding="utf-8")
        assert "visualPointer" not in code
        assert "pointerCheckpoint" not in code
    assert "IsolateCaptures" not in (WINDOWS / "Preview/DesktopDecorationWindow.cs").read_text(encoding="utf-8")
    desktop = (LINUX / "system/x11.py").read_text(encoding="utf-8")
    assert "pointer.hidden" not in desktop
    assert ".window_id" not in desktop
    capture = (MAC / "Capture/DesktopCapture.swift").read_text(encoding="utf-8")
    assert "beginDesktopCapture" not in capture


def test_display_never_decodes_the_execute_receipt_on_the_request_thread():
    # A display-only dictionary lookup used to be able to fail an already dispatched operation.
    runtime = (WINDOWS / "Runtime/NativeIsolatedRuntime.cs").read_text(encoding="utf-8")
    assert 'Wire.Object(result)["errorCode"]' not in runtime
    assert "pointer.Receipt(result)" in runtime


def test_disconnect_owns_held_release_even_if_the_ui_never_exits():
    runtime = (WINDOWS / "Runtime/NativeIsolatedRuntime.cs").read_text(encoding="utf-8")
    assert "StopDisplay(" not in runtime
    close = runtime.split("public void Close()", 1)[1]
    assert close.index("heldDrag.Dispose()") < close.index("child.Stop(") < close.index("pointer.Dispose()")
    ui = (WINDOWS / "AgentPointer/AgentPointer.cs").read_text(encoding="utf-8")
    assert "StopHeldDrag" not in ui and "CancelChild" not in ui


def test_frontends_are_separate_from_the_publisher_and_input_mechanisms():
    for base, folder, suffix in ((MAC, "AgentPointer", "swift"), (WINDOWS, "AgentPointer", "cs")):
        sources = list(base.rglob(f"AgentPointer*.{suffix}"))
        assert sources and all((base / folder) in source.parents for source in sources)
    assert not list((LINUX / "system").glob("agent_pointer*.py"))
    assert (LINUX / "agent_pointer").is_dir()
    # Only consume facts which already exist. Never ask the target app for additional facts.
    for directory, suffix, forbidden in (
        (MAC / "AgentPointer", ".swift", ("AXUIElement", "CGEvent(", "CGWarpMouseCursorPosition", "NSCursor.set(")),
        (WINDOWS / "AgentPointer", ".cs", ("SendInput(", "SetCursorPos(", "SetCursor(", "System.Windows.Automation")),
        (LINUX / "agent_pointer", ".py", ("fake_input(", "warp_pointer(", ".pointer_sequence(", "Atspi.")),
    ):
        for path in directory.rglob("*" + suffix):
            code = path.read_text(encoding="utf-8")
            assert not any(token in code for token in forbidden), path


def test_extra_glyphs_have_consistent_hotspots():
    import json

    from PIL import Image

    folder = ROOT / "assets/agent-pointer"
    rules = json.loads((folder / "roles.json").read_text(encoding="utf-8"))
    dynamic = {
        "normal",
        "press",
        "hold",
        "release",
        "click",
        "double-click",
        "right-click",
        "middle-click",
        "drag",
        "scroll-up",
        "scroll-down",
        "scroll-left",
        "scroll-right",
        "idle",
    }
    glyphs = rules["glyphs"]
    assert not set(glyphs) & dynamic
    assert len(set(glyphs) | dynamic) == 44
    assert set(glyphs) == {image.stem for image in (folder / "glyphs").glob("*.png")}
    for table in ("intents", "keys", "elements", "cursors"):
        assert set(rules[table].values()) <= set(glyphs)
    for name, hotspot in glyphs.items():
        with Image.open(folder / "glyphs" / f"{name}.png") as glyph:
            assert glyph.size == (112, 112) and glyph.mode == "RGBA"
            assert glyph.getbbox() and glyph.getpixel((0, 0))[3] == 0
        assert len(hotspot) == 2 and all(0 <= coord < 56 for coord in hotspot)
    assert glyphs["text"] == [28, 28]
    assert all(rules["intents"][kind] == "text" for kind in ("insert", "replace", "paste"))
