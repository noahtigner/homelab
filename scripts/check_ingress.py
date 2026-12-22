"""Test the deployed HTTPS boundary without printing credentials or API data."""

import base64
import http.client
import ipaddress
import json
import ssl
import subprocess
from pathlib import Path

address = subprocess.check_output(
    ["docker", "exec", "homelab-api-1", "printenv", "SERVER_IP"], text=True
).strip()
host = str(ipaddress.IPv4Address(address))
tls = ssl.create_default_context(cafile="secrets/dashboard.crt")
password = Path("secrets/dashboard_password.txt").read_bytes().strip()
login = "Basic " + base64.b64encode(b"homelab:" + password).decode()


def check(path, expected, authorization=None, health=False):
    conn = http.client.HTTPSConnection(host, 5173, context=tls, timeout=10)
    headers = {"Authorization": authorization} if authorization else {}
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if response.status != expected:
            raise RuntimeError(f"{path}: expected {expected}, got {response.status}")
        if (
            expected == 307
            and response.getheader("location") != f"https://{host}:5173/api/docs"
        ):
            raise RuntimeError("Unexpected API documentation redirect")
        if health and json.load(response).get("status") != "ok":
            raise RuntimeError(f"{path}: unhealthy")
        if path == "/" and expected == 200 and b"<html" not in response.read().lower():
            raise RuntimeError("Dashboard HTML missing")
    finally:
        conn.close()


for route in (
    "/",
    "/api/money/accounts/",
    "/api/docs",
    "/api/diagnostics/diagnostics/",
):
    check(route, 401)
check("/", 401, "Basic aW52YWxpZDppbnZhbGlk")
check("/", 200, login)
check("/api/docs/", 307, login)
check("/api/cache/get/", 404, login)
for route in (
    "/api/",
    "/api/cache/",
    "/api/diagnostics/",
    "/api/diagnostics/docker/container/reverse_proxy/",
    "/api/diagnostics/docker/container/dashboard/",
):
    check(route, 200, login, health=True)
print("PASS TLS, authentication, health routes and disabled cache management")
