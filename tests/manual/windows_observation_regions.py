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

"""Exercise real UIA event routing against the project's isolated WinForms fixture."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from computer_use.client.observation_feed import ObservationFeed
from windows_background_matrix import build, read_json, stop_process


def exercise(folder):
    binary = build(folder, "WindowsSearchForm", ["System.Windows.Forms", "System.Web.Extensions", "System.Drawing"])
    title = "UIA observation " + uuid4().hex
    child = subprocess.Popen([binary, folder, title, "event-probe"])
    try:
        state = folder / "search.json"
        read_json(state)
        with ObservationFeed.regions(str(binary), refresh=10) as feed:
            first = feed.wait(timeout=15)
            assert first is not None and "Search field" in first.text and "Neighbor field" in first.text
            version = first.version
            # UIA registers on a separate MTA. Allow cold registration and
            # the first token-bearing read to finish before measuring changes.
            for index in range(3):
                value = "changed" + uuid4().hex
                pending = folder / "pending.txt"
                pending.write_text(value, encoding="utf-8")
                pending.replace(folder / "next.txt")
                read_json(state, lambda row, expected=value: row["text"] == expected)
                sample = feed.wait_for(lambda item, expected=value: expected in item.text, after=version, timeout=6)
                assert sample is not None
                if index:
                    assert sample.reason == "subtree", (sample.reason, sample.events)
                    assert "Neighbor field" not in sample.text
                version = sample.version
    finally:
        stop_process(child)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        exercise(Path(directory))
