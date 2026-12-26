# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.


from types import SimpleNamespace

import pytest
from held_drag_test_support import load_linux_source

load_linux_source()
from computer_use_linux.contracts.protocol import Failure
from computer_use_linux.objects.read_events import ReadEvents
from computer_use_linux.read.pipeline import NativeQueryPipeline
from computer_use_linux.runtime.native import BINDING_KEYS, binding, query


def test_atspi_event_scope_timeout_and_replacement():
    events = ReadEvents({("surface", 1): "node", ("other", 2): "other-node"})
    after = events.observe("surface")
    scope = SimpleNamespace(
        target={"session": "s", "surface": "surface"},
        request=query({"kind": "readChange", "after": after, "timeoutMs": 1}),
    )
    ctx = SimpleNamespace(check=lambda: None)
    events.record(2, "object:state-changed:focused")
    assert events.wait(scope, ctx, lambda: None)["reason"] == "timeout"
    events.record(1, "object:text-changed:insert")
    events.record(1, "object:text-changed:delete")
    local = events.wait(scope, ctx, lambda: None)
    assert local["sourceNode"] == "node"
    assert local["nextToken"] == events.observe("surface")
    reply = events.wait(scope, ctx, lambda: events.record(1, "object:children-changed:add"))
    assert "sourceNode" not in reply
    assert reply["reason"] == "event"
    assert reply["events"] == ["text", "structure"]
    events.observe("other")
    events.observe("surface")
    assert events.wait(scope, ctx, lambda: None)["reason"] == "unavailable"


@pytest.mark.parametrize("delay", [0, 401])
def test_read_wait_rejects_out_of_range_delay(delay):
    with pytest.raises(Failure):
        query({"kind": "readChange", "after": "events:1", "timeoutMs": delay})


def test_pipeline_preserves_events_arriving_during_collection():
    target = dict.fromkeys(BINDING_KEYS, "s")
    target["capture"] = None
    operation = SimpleNamespace(token="op", target=target, deadline=1000, writable=False)
    ctx = SimpleNamespace(deadline=1000, check=lambda: None)
    events = ReadEvents({("s", 1): "s"})

    def collect(*args):
        events.record(1, "object:state-changed:focused")
        return {
            "session": "s",
            "surface": "s",
            "kind": "nodes",
            "observed": {"id": "sample", "startedAt": 1, "completedAt": 2},
        }

    pipeline = NativeQueryPipeline(
        session="s",
        current=lambda: operation,
        ax=SimpleNamespace(read_events=events, begin=lambda ctx: None, pump=lambda: None),
        directory=SimpleNamespace(validate=lambda target, ctx: None),
        facts=SimpleNamespace(collect=collect),
        text_page=None,
        launch_inspect=None,
        context=None,
        finish=None,
        decode_binding=binding,
        decode_query=query,
        binding_keys=BINDING_KEYS,
    )
    params = {
        "operation": "op",
        "target": target,
        "query": {"kind": "nodes", "fields": ["name"], "maxNodes": 1, "maxDepth": 0},
    }
    graph = pipeline.run(params, ctx)
    after = dict(graph["read"]["details"])["change_token"]["data"]
    params["query"] = {"kind": "readChange", "after": after, "timeoutMs": 10}
    result = pipeline.run(params, ctx)
    assert result["reason"] == "event"
    assert result["events"] == ["focus"]
