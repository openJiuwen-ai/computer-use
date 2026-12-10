# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window geometry and title can identify a surface only within its owner process."""

from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def window_types(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.objects.native_accessibility import NativeAccessibility
    from computer_use_linux.objects.registry import Window
    from computer_use_linux.system.x11 import X11

    return NativeAccessibility, Window, X11


@pytest.mark.parametrize(
    ("x_pid", "provider_pid", "matches"), [(0, 0, False), (0, 267, False), (193, 267, False), (267, 267, True)]
)
def test_title_and_geometry_cannot_bind_a_foreign_accessibility_root(window_types, x_pid, provider_pid, matches):
    native, window, _ = window_types
    frame = (10, 15, 200, 125)
    root = object()
    ax = SimpleNamespace(
        rect=lambda obj: frame,
        atspi=SimpleNamespace(Accessible=SimpleNamespace(get_name=lambda obj: "Document")),
        call=lambda method, obj: method(obj),
        glib=SimpleNamespace(Error=OSError),
    )
    found = native.matching_window(ax, window(100, "Document", "owner", x_pid, frame), [(root, provider_pid, "")])
    assert found is (root if matches else None)


@pytest.mark.parametrize(("same_client", "expected"), [(True, 267), (False, None)])
def test_xres_can_return_the_server_client_base_for_a_nonbase_xid(window_types, same_client, expected):
    _, _, x11 = window_types
    client_base, window = 0x400000, 0x400001
    row = SimpleNamespace(spec=SimpleNamespace(client=client_base, mask=2), value=[267])
    backend = SimpleNamespace(
        _clipboard_resource_version=lambda: (1, 2),
        _same_resource_client=lambda first, second: same_client and {first, second} == {client_base, window},
        d=SimpleNamespace(res_query_client_ids=lambda args: SimpleNamespace(ids=[row])),
    )
    assert x11._resource_pid(backend, window) == expected


@pytest.mark.parametrize("partial", [False, True])
def test_visible_window_summary_uses_existing_directory_and_excludes_unmapped_windows(window_types, partial):
    from computer_use_linux.windowing.native_directory import NativeDirectory

    _, window, _ = window_types
    calls = []

    def windows(*, ctx, notes):
        calls.append("catalogue")
        if partial:
            notes.append("window enumeration incomplete")
        return [window("one", "Editor", "App", 1, (0, 0, 10, 10), process_start="birth"),
                window("two", "Hidden", "App", 1, (0, 0, 10, 10), process_start="birth", mapped=False)]

    backend = SimpleNamespace(
        desktop=SimpleNamespace(windows=windows), registry=SimpleNamespace(window=lambda w: SimpleNamespace(window=w)),
        ax=SimpleNamespace(applications=lambda **_: [], glib=SimpleNamespace(Error=OSError)), installed=lambda: [],
    )
    directory = NativeDirectory(backend, None, "session")
    row, = directory.applications(SimpleNamespace(check=lambda: None), window_summary=True)["applications"]
    assert calls == ["catalogue"]
    assert row.get("windowSummary") == (None if partial else {"count": 1, "titles": ["Editor"]})
