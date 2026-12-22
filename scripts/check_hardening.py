"""Verify the live production containers with Docker's read-only inspection API."""

import json
import subprocess
import sys
from collections import Counter

compose = ["docker", "compose", "-f", "compose.dev.yml", "-f", "compose.pro.yml"]
ids = subprocess.check_output([*compose, "ps", "-aq"], text=True).split()
if not ids:
    sys.exit("No production containers found")

expected = set(
    subprocess.check_output([*compose, "config", "--services"], text=True).split()
)
optional = {"speedtest", "go_autocomplete"}
running = Counter()
issues = []


def check(condition, message):
    if not condition:
        issues.append(f"{name}: {message}")


for container in json.loads(subprocess.check_output(["docker", "inspect", *ids])):
    config = container["Config"]
    host = container["HostConfig"]
    service = config["Labels"]["com.docker.compose.service"]
    name = container["Name"].lstrip("/")
    if not container["State"]["Running"]:
        continue
    running[service] += 1
    check(not host["Privileged"] and not host["CapAdd"], "extra privileges")
    check(
        "no-new-privileges:true" in (host["SecurityOpt"] or []),
        "privilege escalation allowed",
    )
    check(
        all((host["Memory"], host["NanoCpus"], (host["PidsLimit"] or 0) > 0)),
        "missing resource limit",
    )
    log = host["LogConfig"]["Config"]
    check(log.get("max-size") == "10m" and log.get("max-file") == "3", "log rotation")
    if service not in {"pihole", "plex"}:
        check(config["User"].split(":")[0] not in ("", "0", "root"), "root user")
        check(
            host["ReadonlyRootfs"] and "ALL" in (host["CapDrop"] or []),
            "rootfs or capabilities",
        )
    if service != "plex":
        check(host["NetworkMode"] != "host", "host networking")
    if service not in {"traefik", "pihole", "go_autocomplete"}:
        check(not host["PortBindings"], "unexpected published ports")
    if service == "container_status":
        check(host["NetworkMode"] == "none", "collector has network access")
    if service == "api":
        keys = {entry.split("=", 1)[0] for entry in config["Env"]}
        check(
            not keys.intersection(
                {
                    "GITHUB_TOKEN",
                    "LEETCODE_SESSION",
                    "LEETCODE_CSRF_TOKEN",
                    "OGP_IO_API_KEY",
                    "NAS_API_USERNAME",
                    "NAS_API_PASSWORD",
                }
            ),
            "credentials in environment",
        )
    for mount in container["Mounts"]:
        dest = mount["Destination"]
        if mount["Source"].endswith("/docker.sock") or dest.endswith("/docker.sock"):
            check(service == "container_status", "Docker socket access")
        if dest.startswith("/run/secrets/") or dest == "/media":
            check(not mount["RW"], f"writable {dest}")
        check(
            not (
                mount["Type"] == "bind"
                and (dest.startswith("/app") or dest.endswith(".py"))
            ),
            "source bind mount",
        )

for name in expected - optional:
    check(
        running[name] == (2 if name == "api" else 1), "unexpected running replica count"
    )
if issues:
    sys.exit("\n".join(issues))
print(f"PASS runtime controls for {running.total()} containers")
