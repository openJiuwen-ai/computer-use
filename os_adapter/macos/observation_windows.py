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

"""Optional macOS window discovery for observation clients."""

import json
import select
import subprocess
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def owners(name):
    script = Path(__file__).with_name("ax_owners.swift")
    with subprocess.Popen(
        ["/usr/bin/swift", str(script), name], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as child:

        def current():
            child.stdin.write(b"windows\n")
            child.stdin.flush()
            if not select.select([child.stdout], [], [], 10)[0]:
                raise TimeoutError("Window discovery timed out")
            rows = json.loads(child.stdout.readline())
            if not rows:
                return ()
            row = max(rows, key=lambda r: r["width"] * r["height"])
            return tuple(row[k] for k in ("name", "pid", "id", "width", "height"))

        try:
            yield current
        finally:
            child.terminate()
            try:
                child.wait(2)
            except subprocess.TimeoutExpired:
                child.kill()
