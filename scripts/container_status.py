"""Publish only running container names. No HTTP listener or user input."""

import json
import time
from pathlib import Path

import docker

client = docker.from_env(timeout=5)
target = Path("/status/running.json")
pending = target.with_suffix(".tmp")
while True:
    running = client.containers.list(sparse=True)
    # Sparse list responses have Names; .name requires a separate full inspection.
    names = [c.attrs["Names"][0].removeprefix("/") for c in running]
    pending.write_text(json.dumps(names))
    pending.replace(target)
    time.sleep(10)
