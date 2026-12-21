# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep reference ordering and isolation with the current native allocator."""

import pytest
from compat_read_fixtures import snapshot_from_wire
from computer_use.interaction.read.numbering.pipeline import number_snapshots
from computer_use.interaction.read.numbering.references import read_references
from computer_use.pipeline.core import Control

from regression.test_migrated_read_provider_facts import observation, value


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("backend", ["linux", "windows"])
def test_allocator_preserves_typed_aliases_across_duplicates_and_scopes(backend):
    references = read_references("driver", backend)
    key = ("surface雪", "window", "node😀")
    assert references.reference_batch((key, tuple(key), "next")) == ("0", "0", "1")
    assert references.reference(key) == "0"
    assert references.scoped_batch("other", "window", ("node😀", "node😀")) == ("2", "2")
    assert references.reference(("other", "applicationMenu", "node😀")) == "3"
    assert read_references("new driver", backend).reference(key) == "0"


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("backend", ["linux", "windows"])
def test_native_numbering_interleaves_preview_then_assigns_hidden_nodes(backend):
    def part(surface, hidden):
        raw = observation(backend)
        raw["session"] = "driver"
        raw["read"]["details"][1][1] = value(surface)
        root = raw["nodes"][0]
        raw["nodes"] = [{**root, "id": hidden, "properties": None}, root]
        return snapshot_from_wire(raw)

    references = read_references("driver", backend)
    inputs = [part("one", "hidden-one"), part("two", "hidden-two")]
    previews, markers = [], []

    def observe(event):
        if event.path[-1] == "PreviewSnapshot" and event.phase == "enter":
            previews.append(event.path)
            if len(previews) == 2:
                # Only the first visible root is allocated between previews.
                markers.append(references.reference("between previews"))

    first, second = number_snapshots(inputs, references, _control=Control(diagnostic=observe))
    assert len(previews) == 2 and markers == ["1"]
    assert first.refs == {"0": "root", "3": "hidden-one"}
    assert second.refs == {"2": "root", "4": "hidden-two"}
    assert first.capture is inputs[0].capture and second.capture is inputs[1].capture
    assert tuple(first.refs.values()) == first.source_tokens
    assert tuple(second.refs.values()) == second.source_tokens


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("backend", ["macos", "linux", "windows"])
def test_only_new_scoped_objects_need_a_numbering_preview(backend, monkeypatch):
    from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
    from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
    from computer_use.interaction.read.presentation.document import DisplayDocument

    def part(surface, *, name="Start", child="hidden", scope="window"):
        raw = observation(backend)
        raw["read"]["details"][1][1] = value(surface)
        root = raw["nodes"][0]
        root["properties"][1]["value"] = value(name)
        raw["nodes"] = [{**root, "id": child, "properties": None}, root]
        return snapshot_from_wire(raw, scope=scope)

    references = read_references("session", backend)
    previews = []
    preview = NativeSnapshot.preview_tokens

    def count(snapshot, *args):
        previews.append(snapshot)
        return preview(snapshot, *args)

    monkeypatch.setattr(NativeSnapshot, "preview_tokens", count)
    first, = number_snapshots((part("one"),), references)
    again, = number_snapshots((part("one", name="New title"),), references)
    assert first.refs == again.refs == {"0": "root", "1": "hidden"}
    assert "New title" in DisplayDocument.tree(prepare_snapshot(again, public_api=True)).text
    assert len(previews) == 1

    changed, other, menu = number_snapshots((
        part("one", child="extra"), part("two"), part("one", scope="applicationMenu"),
    ), references)
    assert len(previews) == 4
    assert changed.refs == {"0": "root", "4": "extra"}
    assert other.refs == {"2": "root", "5": "hidden"}
    assert menu.refs == {"3": "root", "6": "hidden"}

    def stop():
        raise InterruptedError("stopped before renumbering")

    with pytest.raises(InterruptedError, match="stopped before renumbering"):
        number_snapshots((again,), references, _control=Control(remaining=stop))


@pytest.mark.parametrize("backend", ["macos", "linux", "windows"])
def test_repeated_acquisition_uses_known_numbers_for_current_facts_only(native_read, backend):
    import json
    from types import SimpleNamespace

    from computer_use.interaction.read.accessibility.frame import NativeReadCapture
    from computer_use.interaction.read.acquisition.facts.model import (
        CollectedFacts,
        FactProfile,
        FactReadRequest,
        FactScope,
    )
    from computer_use.interaction.read.acquisition.facts.passes.normalize_native_facts import create
    from computer_use.interaction.read.app import NativeAppReader
    from computer_use.native.contracts import Binding

    app = NativeAppReader(SimpleNamespace(platform=backend))
    normalize = create(reader=app.reader)

    def acquire(surface="one", session="driver", name="Before"):
        raw = observation(backend)
        raw["session"] = session
        raw["read"]["details"][1][1] = value(surface)
        root = raw["nodes"][0]
        root["properties"][1]["value"] = value(name)
        raw["nodes"] = [{**root, "id": "hidden", "properties": None}, root]
        data = json.dumps(raw).encode()
        frame = native_read.open_read_frame("json", data, len(data))
        assert app.reader.display_references(session).reference("hidden") == "0"
        target = Binding(session, "process", "window", surface, "root")
        request = FactReadRequest(SimpleNamespace(token="lease", remaining=lambda: 1000))
        profile = FactProfile(FactScope(request, target), [], 1, {})
        return normalize(CollectedFacts(profile, NativeReadCapture(frame.capture("window", []))), Control())

    first = acquire()
    published, = app.number_snapshots((first,))
    assert first.refs == {"0": "hidden", "1": "root"}
    assert published.refs == {"0": "root", "1": "hidden"}
    updated = acquire(name="After")
    assert updated.capture is not first.capture
    assert updated.capture.node_view("root")["name"] == "After"
    assert app.number_snapshots((updated,))[0] is updated
    assert updated.refs == published.refs
    # A known token on a new surface has no public number yet. The original
    # acquisition allocator still owns its own source order and session.
    other = acquire(surface="other")
    assert other.refs == first.refs
    assert app.number_snapshots((other,))[0].refs == {"2": "root", "3": "hidden"}
    restarted = acquire(session="next")
    assert restarted.refs == first.refs
    assert app.number_snapshots((restarted,))[0].refs == published.refs
