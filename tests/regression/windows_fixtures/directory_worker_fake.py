# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Answer the driver's directory-worker protocol after a fixed delay, like a desktop with a stalled window."""

import json
import sys
import time

delay = float(sys.argv[1])
for line in sys.stdin:
    request = json.loads(line.lstrip("\ufeff"))
    time.sleep(delay)
    sys.stdout.write(json.dumps({"id": request["id"], "windows": [], "notes": []}) + "\n")
    sys.stdout.flush()
