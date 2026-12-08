# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An optional classification timeout must still deliver the requested parent pixels."""

import asyncio
import base64
from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace

from computer_use.client.factory import session_controller
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.images.capture import WindowImage
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.native.contracts import Knowledge
from computer_use.native.lifecycle import CallLifecycle
from computer_use.native.scopes import WorkingWindow
from computer_use.protocol.captures import decode_capture
from computer_use.session.interfaces import DirectoryMembership, WindowIdentity, WindowMembership
from computer_use.session.observation_data import observation_data
from PIL import Image

from regression.test_compat_sharing_companion_collection import window


class ReadScope(SimpleNamespace):
    """A weak-referenceable public read scope."""


def test_parent_image_and_explicit_child_reread_are_published_after_probe_budget(native_read):
    parent, child = window("A"), window("C", parent="A")
    directory = {
        "kind": "surfaces", "platform": "macos", "session": "session", "application": "application",
        "observed": {"id": "directory", "startedAt": 1, "completedAt": 2}, "surfaces": [parent, child],
        "focusedWindow": "A", "rootDiscoveryComplete": True, "stopReasons": [], "endedWindows": [],
        "provider": {"status": "notRequested", "attribute": None, "writeStatus": None},
    }
    port = SimpleNamespace(connection=SimpleNamespace(
        session="session", session_identity=(1, "session"), platform="macos", capabilities=(),
        retain_session=lambda _: nullcontext(),
    ))
    port.calls = CallLifecycle(port)
    controller = session_controller(port)
    state = controller.interfaces.windows.application("session", "application", "Fixture")
    state.reconcile(directory, DirectoryMembership(True, tuple(
        WindowMembership(WindowIdentity.of(item), Knowledge.YES) for item in directory["surfaces"]
    )))
    state.windows = {int(ref): key for ref, key in
                     controller.interfaces.windows.register_directory(directory, "Fixture").items()}
    state.anchor = WorkingWindow("application", "Fixture", member_target(state, parent))
    app = ReadScope(_instance=state, _anchor="A", _context="A", _image=None)
    controller.register(app, {"selector": "Fixture"})
    adopt(controller, app, directory)
    buffer = BytesIO()
    Image.new("RGB", (20, 10), "white").save(buffer, format="PNG")
    target = replace(member_target(state, parent), node=None, capture="parent-pixels")
    png = decode_capture({
        "id": "parent-pixels", "kind": "window", "scope": target.surface,
        "startedAt": 1, "completedAt": 2, "width": 20, "height": 10,
        "png": base64.b64encode(buffer.getvalue()).decode(),
    }, "window")
    image = WindowImage(target, png, {}, {"nativeSpace": "screen", "toNative": (1, 0, 0, 1, 0, 0)})
    pipeline = InterfaceReadPipeline(controller)
    calls = []

    async def member(_owner, item, view, **_):
        calls.append((item["window"], view))
        if item["window"] == "A":
            return WindowPart(member_target(state, item), image=image)
        assert view == "tree", "a child pixel request would block before the parent can be delivered"
        return WindowPart(member_target(state, item), gaps=(ObservationGap(
            "tree", "observation_incomplete", "optional observation budget exhausted; retain the window's pixels",
        ),))

    pipeline.windows.member = member
    result = asyncio.run(pipeline.collect_resolved(app, "image", False, None, directory, None, None, None))
    assert calls == [("A", "image"), ("C", "tree")]
    assert result.screenshot is not None
    assert "Automatic child pixels were not requested" in result.text
    assert 'app.read(window=1, view="both")' in result.text
    assert "Capture status (system sharing indicator" not in result.text
    metadata = observation_data(result)
    assert metadata["partial"]
    coverage = {row["window"]: row for row in metadata["window_coverage"]}
    assert "image" in coverage["A"]["included"]
    assert "image" in coverage["C"]["missing"]
    assert "image" not in coverage["C"]["attempted"]
