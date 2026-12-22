from functools import wraps
from typing import Callable

import requests

from api.config import Settings
from api.utils.local_tls import local_request


def pihole_request(method: str, url: str, **kwargs) -> requests.Response:
    return local_request(method, url, Settings.PIHOLE_CA, **kwargs)


def _pihole_login() -> str:
    url = f"{Settings.PIHOLE_API_BASE}/api/auth"
    data = {"password": Settings.PIHOLE_API_PASSWORD}
    r = pihole_request("POST", url, json=data)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise Exception(f"Pi-hole login failed: {data['error']}")
    if "session" not in data:
        raise Exception("Pi-hole login failed: No session token returned")
    if data["session"].get("valid") is False or not data["session"].get("sid"):
        raise Exception("Pi-hole login failed: Unsuccessful status")
    return data["session"]["sid"]


def _pihole_logout(sid: str) -> None:
    url = f"{Settings.PIHOLE_API_BASE}/api/auth"
    headers = {"X-FTL-SID": sid}
    r = pihole_request("DELETE", url, headers=headers)
    r.raise_for_status()


def pihole_session(func: Callable) -> Callable:
    @wraps(func)
    async def wrapper(*args, **kwargs):
        sid = _pihole_login()
        try:
            result = await func(sid=sid, *args, **kwargs)
        finally:
            _pihole_logout(sid)
        return result

    return wrapper
