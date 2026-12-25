# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A launched window read waits out a document that is still only startup placeholders."""

import asyncio
from types import SimpleNamespace

from computer_use.interaction.read.app_read.model import ReadRequest
from computer_use.interaction.read.app_read.startup_tree import (
    launched_tree_needs_settle,
    launched_view_needs_settle,
    settle_launched_tree,
    startup_document_unready,
)
from computer_use.interaction.read.model import AppObservation

LOADING = (
    'Window 0: "Visual Studio Code", App: "Code"\n'
    'Region: 17 文档 Document text: "\ufffc\\n\ufffc\\n\ufffc\\n\ufffc", Control value: workbench.html\n'
)
READY = (
    'Window 0: "Untitled-2 - Visual Studio Code", App: "Code"\n'
    'Region: 17 文档 Document text: "\ufffc\\nFile\\nEdit\\nUntitled-2"\n'
)


def _observation(text, launch=None):
    return AppObservation(
        selection=None,
        target=None,
        applications=None,
        source_directory=None,
        directory=None,
        tree=None,
        image=None,
        document=SimpleNamespace(text=text),
        refs={},
        windows={},
        gaps=(),
        scope_confirmed=True,
        launch=launch,
    )


def test_startup_placeholder_document_is_unready_until_readable_text_arrives():
    assert startup_document_unready(LOADING)
    assert not startup_document_unready(READY)
    assert startup_document_unready('Document text: "\ufffc\\n\ufffc", Control value: workbench.html')
    assert not startup_document_unready('Window 0: "Calculator"\n1 按钮 7\n')
    assert not startup_document_unready("")


def test_only_a_launched_placeholder_tree_is_settled():
    request = ReadRequest("Visual Studio Code", view="tree")
    assert launched_tree_needs_settle(request, _observation(LOADING, launch={"dispatch": "dispatched"}))
    assert not launched_tree_needs_settle(request, _observation(LOADING, launch=None))
    assert not launched_tree_needs_settle(request, _observation(READY, launch={"dispatch": "dispatched"}))
    assert not launched_tree_needs_settle(
        ReadRequest("Visual Studio Code", view="image"),
        _observation(LOADING, launch={"dispatch": "dispatched"}),
    )


def test_public_view_settles_only_the_launched_placeholder_tree():
    launch = {"detail": "opened"}
    assert launched_view_needs_settle(launch, "tree", None, LOADING)
    assert not launched_view_needs_settle(None, "tree", None, LOADING)
    assert not launched_view_needs_settle(launch, "tree", None, READY)
    assert not launched_view_needs_settle(launch, "image", None, LOADING)


def test_launched_read_returns_the_later_document_and_keeps_the_launch_receipt():
    request = ReadRequest("Visual Studio Code", view="tree")
    launch = {"dispatch": "dispatched", "detail": "opened"}
    reads = []

    async def read_again(next_request):
        reads.append(next_request)
        return _observation(READY)

    settled = asyncio.run(
        settle_launched_tree(request, _observation(LOADING, launch=launch), read_again, settle_ms=1000)
    )
    assert settled.text == READY
    assert settled.launch == launch
    assert len(reads) == 1
    assert reads[0].allow_launch is False
