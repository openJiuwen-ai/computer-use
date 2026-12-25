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


@contextmanager
def window_events():
    baseline = {}
    reset = _active.set(baseline)
    try:
        yield baseline
    finally:
        _active.reset(reset)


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
