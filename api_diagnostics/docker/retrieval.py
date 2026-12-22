import json
import time
from pathlib import Path

SNAPSHOT = Path("/status/running.json")


def running_containers() -> list[str] | None:
    try:
        if time.time() - SNAPSHOT.stat().st_mtime < 35:
            return json.loads(SNAPSHOT.read_text())
    except OSError, ValueError:
        pass
    return None


def ping_docker() -> bool:
    return running_containers() is not None


def is_container_running(container_name: str) -> bool:
    return container_name in (running_containers() or [])
