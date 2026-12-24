# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An App-wide read of a background application's only window grants its convenience input context."""

import asyncio
from types import SimpleNamespace

import pytest
from compat_application_fixtures import directory, setup, surface
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.views.source import observation_source
from computer_use.interaction.read.views.window_transition import finish_window_transition
from computer_use.session.interfaces import WindowIdentity


def delivered_context(facts, principal="a"):
    controller, app = setup(*facts["surfaces"])
    permitted = {item["window"]: item for item in facts["surfaces"]}
    item = permitted[principal]
    part = SimpleNamespace(
        identity=WindowIdentity.of(item), target=member_target(app._instance, item), tree=object(), image=None,
    )
    batch = SimpleNamespace(
        scope=SimpleNamespace(directory=facts, principal_error=None, context_window=principal, members=permitted),
        plan=SimpleNamespace(strict_window=False, principal=principal, selection_error=None),
        parts=[part],
        gaps=[],
    )
    request = SimpleNamespace(related=None, view="tree", full=False, preparation=None, on_observation=None)
    app._context = None
    asyncio.run(finish_window_transition(SimpleNamespace(controller=controller), app, request, batch, observation_source("windows")))
    return app._context


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (directory(surface("a"), focus=None), "a"),
        (directory(surface("a"), surface("b"), focus="a"), "a"),
        (directory(surface("a"), surface("b"), focus=None), None),
        (directory(surface("a"), focus=None, partial=True), None),
    ],
    ids=["sole-background-window", "focused-member", "several-background-roots", "incomplete-catalogue"],
)
def test_app_read_context_follows_the_proven_receiver(facts, expected):
    assert delivered_context(facts) == expected
