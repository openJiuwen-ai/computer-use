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

"""CLI and compatibility imports for the SDK background observer."""

import logging
import sys

from computer_use.client.observation_feed import (
    Delivery,
    DeltaCursor,
    ObservationFeed,
    ObservedApp,
    RefreshPolicy,
    Snapshot,
    native_samples,
    read_tree,
)

__all__ = [
    "Delivery",
    "DeltaCursor",
    "ObservationFeed",
    "ObservedApp",
    "RefreshPolicy",
    "Snapshot",
    "native_samples",
    "read_tree",
]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if len(sys.argv) != 2:
        raise SystemExit("Usage: observation_feed.py APP_NAME")
    with ObservationFeed(sys.argv[1]) as feed:
        for sample in feed.subscribe():
            elapsed = round(1000 * (sample.finished - sample.started))
            logging.getLogger(__name__).info("%d %s %d %d", sample.version, sample.reason, len(sample.text), elapsed)
