# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Answer the driver's directory-worker protocol after a delay, like a desktop with a stalled window.

The delay argument is a comma-separated list applied per request; the last value repeats.
"""

import json
import sys
import time

delays = [float(value) for value in sys.argv[1].split(",")]
for count, line in enumerate(sys.stdin):
    request = json.loads(line.lstrip("\ufeff"))
    time.sleep(delays[min(count, len(delays) - 1)])
    sys.stdout.write(json.dumps({"id": request["id"], "windows": [], "notes": []}) + "\n")
    sys.stdout.flush()
