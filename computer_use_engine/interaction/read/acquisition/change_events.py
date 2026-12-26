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


"""Keep a window event baseline only for the duration of an opted-in read."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace

_active = ContextVar("window_read_events", default=None)


class EventBaseline(dict):
    """Only index bindings registered while collecting this particular observation."""

    def __init__(self):
        super().__init__()
        self.sources = {}

    def resolve(self, verdict):
        node = verdict.source_node
        if verdict.reason != "event" or not node or not verdict.events:
            return None
        if not set(verdict.events).issubset({
            "property", "focus", "text", "selection", "AXValueChanged", "AXTitleChanged",
            "AXSelectedTextChanged", "AXSelectedChildrenChanged", "AXFocusedUIElementChanged",
        }):
            return None
        match = self.sources.get(node)
        if match is None:
            return None
        ref, binding = match
        target = self.get("target")
        if target is not None:
            if (binding.session, binding.surface) != (target.session, target.surface):
                return None
        elif binding.session != self.get("session"):
            return None
        return ref, binding


def index_source(ref, binding):
    baseline = _active.get()
    if baseline is None or binding.capture is not None:
        return
    if not binding.node or not binding.surface:
        return
    previous = baseline.sources.get(binding.node)
    if binding.node in baseline.sources and (not previous or previous[1] != binding):
        baseline.sources[binding.node] = None
    else:
        baseline.sources[binding.node] = (ref, binding)


@contextmanager
def window_events():
    baseline = EventBaseline()
    reset = _active.set(baseline)
    try:
        yield baseline
    finally:
        _active.reset(reset)


def remember_application(stamp):
    """Prefer the generation captured by this read over a narrower window token."""
    baseline = _active.get()
    if baseline is not None and stamp and stamp.get("token"):
        baseline.clear()
        baseline.update(stamp)


def remember_window(target, snapshot):
    baseline = _active.get()
    if baseline is None:
        return
    if target.session != snapshot.session or target.surface != snapshot.surface:
        return
    if not snapshot.change_token or not target.surface or target.capture is not None:
        return
    if target.node is None:
        if not snapshot.roots:
            return
        target = replace(target, node=snapshot.roots[0])
    # Keep the earliest token during pagination. A driver may switch its
    # active subscription when a different window is read.
    previous = baseline.get("target")
    if previous is None or previous.surface != target.surface or previous.session != target.session:
        baseline.update(target=target, token=snapshot.change_token)


async def element_baseline(controller, ui, binding, budget):
    """Subscribe before sampling so a change during the sample is not lost."""
    if _active.get() is None or budget is None or budget < 150:
        return {}
    capabilities = controller.transport.capabilities
    if "nativeReadEvents" in capabilities or "nativeAppChangeEvents" not in capabilities:
        return {}
    running = controller.state(ui).running
    if running is None or running.session != binding.session:
        return {}
    port = controller.port
    with port.calls.claim(budget) as remaining:
        async with port.calls.operation(None, remaining) as read:
            return await port.app_changes(read.token, read.target, running.application, read.remaining())
