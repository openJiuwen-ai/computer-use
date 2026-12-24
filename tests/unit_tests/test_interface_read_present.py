import asyncio
from types import SimpleNamespace

from computer_use.interaction.read.views import pipeline as module
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline


def _pipeline():
    pipeline = InterfaceReadPipeline.__new__(InterfaceReadPipeline)
    pipeline.controller = object()
    pipeline.windows = object()
    pipeline.preparation = object()
    return pipeline


def test_interface_read_presents_collected_windows(monkeypatch):
    calls = []

    async def transition(*_):
        calls.append("transition")
        return ["note"], None

    async def images(*_):
        calls.append("images")
        return "pixels"

    async def application(*_):
        calls.append("application")
        return "app-root"

    monkeypatch.setattr(module, "finish_window_transition", transition)
    monkeypatch.setattr(module, "displayed_members", lambda batch: ["member"])
    monkeypatch.setattr(module, "window_images", images)
    monkeypatch.setattr(module, "render_members", lambda *args: calls.append("render") or "document")
    monkeypatch.setattr(module, "application_content", application)
    monkeypatch.setattr(module, "deliver_windows", lambda *args: ("delivered", args[-4:]))
    batch = SimpleNamespace(scope=SimpleNamespace(directory={}))
    source = SimpleNamespace(launch_receipt=lambda first: first)

    observation = asyncio.run(_pipeline().present("ui", "request", batch, source, None, "control"))

    assert observation == ("delivered", ("pixels", "document", "app-root", ["note"]))
    assert calls == ["transition", "images", "render", "application"]


def test_interface_read_returns_terminal_transition(monkeypatch):
    async def transition(*_):
        return [], "closed"

    monkeypatch.setattr(module, "finish_window_transition", transition)

    assert asyncio.run(_pipeline().present("ui", "request", object(), object(), None, "control")) == "closed"
