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


"""Bounded notification history for the currently observed AT-SPI surface."""

from time import monotonic, sleep

from computer_use_linux.contracts.protocol import token


def event_kind(name):
    if name.endswith(":focused"):
        return "focus"
    if name.endswith(":selected"):
        return "selection"
    if name.startswith("object:text-changed"):
        return "text"
    if name.startswith("object:children-changed") or name == "window:destroy":
        return "structure"
    return "property"


class ReadEvents:
    def __init__(self, keys):
        self.keys = keys
        self.surface = None
        self.epoch = None
        self.sequence = 0
        self.latest = {}
        self.source = None
        self.source_start = 0

    def observe(self, surface):
        if self.surface != surface:
            self.surface = surface
            self.epoch = token("events")
            self.sequence = 0
            self.latest.clear()
            self.source = None
            self.source_start = 0
        return f"{self.epoch}:{self.sequence}"

    def record(self, key, name):
        if (self.surface, key) in self.keys:
            source = None if event_kind(name) == "structure" else self.keys[self.surface, key]
            if source != self.source:
                self.source_start = self.sequence
                self.source = source
            self.sequence += 1
            self.latest[event_kind(name)] = self.sequence

    def version(self, surface, after):
        epoch, _, number = after.rpartition(":")
        if surface != self.surface or epoch != self.epoch:
            return None
        if len(number) > 20 or not number.isascii() or not number.isdecimal():
            return None
        version = int(number)
        return version if version <= self.sequence else None

    def wait(self, scope, ctx, pump):
        started = monotonic()
        deadline = started + scope.request["timeoutMs"] / 1000
        surface = scope.target["surface"]
        after = scope.request["after"]
        version = self.version(surface, after)
        reason, events = "unavailable", []
        while version is not None:
            ctx.check()
            pump()
            ctx.check()
            events = [kind for kind, last in self.latest.items() if last > version]
            left = deadline - monotonic()
            if events or left <= 0:
                reason = "event" if events else "timeout"
                break
            sleep(min(left, 0.01))
        result = {
            "kind": "readChange",
            "session": scope.target["session"],
            "surface": surface,
            "after": after,
            "reason": reason,
            "events": events,
            "elapsedMs": int((monotonic() - started) * 1000),
        }
        if reason == "event" and version >= self.source_start and self.source:
            result["sourceNode"] = self.source
            result["nextToken"] = f"{self.epoch}:{self.sequence}"
        return result
