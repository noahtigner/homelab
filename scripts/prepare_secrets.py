"""Provision local secrets without printing or replacing existing credentials."""

import base64
import hashlib
import ipaddress
import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path


def provision(path, value):
    if not path.exists():
        with path.open("x") as f:
            f.write(value + "\n")
    return path.read_text().strip()


def main():
    os.umask(0o077)
    folder = Path("secrets")
    folder.mkdir(exist_ok=True)
    folder.chmod(0o700)
    tls = folder / "tls"
    tls.mkdir(exist_ok=True)
    tls.chmod(0o755)
    # Export only the public CA. Never mount the Pi-hole private key in the API.
    source = Path("etc-pihole/tls_ca.crt")
    if source.is_file():
        public_ca = subprocess.check_output(["openssl", "x509", "-in", source])
        with tempfile.NamedTemporaryFile(dir=tls, delete=False) as tmp:
            tmp.write(public_ca)
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, tls / "pihole.crt")
    password = provision(folder / "dashboard_password.txt", secrets.token_urlsafe(32))
    if len(password) < 32:
        raise ValueError("Expected a generated dashboard credential")
    basic = base64.b64encode(f"homelab:{password}".encode())
    verifier = hashlib.sha256(basic).hexdigest()
    if provision(folder / "dashboard_verifier.txt", verifier) != verifier:
        raise ValueError("Dashboard password and verifier differ")
    config = json.loads(
        subprocess.check_output(
            ["docker", "compose", "-f", "compose.dev.yml", "config", "--format", "json"]
        )
    )
    ip = ipaddress.IPv4Address(config["services"]["api"]["environment"]["SERVER_IP"])
    cert = folder / "dashboard.crt"
    key = folder / "dashboard.key"
    if not key.exists() and not cert.exists():
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:P-256",
                "-nodes",
                "-days",
                "365",
                "-subj",
                f"/CN={ip}",
                "-addext",
                f"subjectAltName=IP:{ip}",
                "-addext",
                "basicConstraints=critical,CA:FALSE",
                "-addext",
                "extendedKeyUsage=serverAuth",
                "-keyout",
                key,
                "-out",
                cert,
            ],
            check=True,
        )
    if not key.exists() or not cert.exists():
        raise ValueError("Incomplete dashboard certificate pair")
    rules = ["user default off resetpass -@all"]
    for user, permissions in (
        ("api", "~* +get +set +del +ping"),
        ("speedtest", "~speedtest +set +ping"),
    ):
        password = provision(
            folder / f"redis_{user}_password.txt", secrets.token_hex(32)
        )
        if not password:
            raise ValueError(f"Empty Redis password for {user}")
        digest = hashlib.sha256(password.encode()).hexdigest()
        rules.append(f"user {user} on #{digest} -@all +client|setinfo {permissions}")
    acl = "\n".join(rules)
    if provision(folder / "redis.acl", acl) != acl:
        raise ValueError(
            "Redis ACL and client passwords differ; reconcile before deploy"
        )

    # Read the dev configuration for Compose's .env interpolation rules. Production
    # receives only file mounts, so credentials do not appear in container metadata.
    api_env = config["services"]["api"]["environment"]
    credentials = (
        "GITHUB_TOKEN",
        "LEETCODE_SESSION",
        "LEETCODE_CSRF_TOKEN",
        "OGP_IO_API_KEY",
        "NAS_API_USERNAME",
        "NAS_API_PASSWORD",
    )
    for name in credentials:
        value = api_env[name] or ""
        if not value and name in {
            "OGP_IO_API_KEY",
            "NAS_API_USERNAME",
            "NAS_API_PASSWORD",
        }:
            raise ValueError(f"Missing required setting: {name}")
        if "\n" in value or "\r" in value:
            raise ValueError(f"Expected a single-line setting: {name}")
        target = folder / name
        if target.is_symlink():
            raise ValueError(f"Refusing symlink: {target}")
        if not target.exists() or target.read_text() != value:
            with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as tmp:
                tmp.write(value)
            os.replace(tmp.name, target)

    # Compose file secrets are bind mounts; grant only the service UIDs access.
    readers = {
        **{name: [10001] for name in credentials},
        "redis.acl": [999],
        "cloudflare_tunnel_token.txt": [65532],
        "postgres_n8n_admin_password.txt": [999],
        "n8n_postgres_password.txt": [999],
        "dashboard_verifier.txt": [10001, 10002],
        "redis_api_password.txt": [10001],
        "pihole_password.txt": [10001],
        "ga4_credentials.json": [10001],
        "monarchmoney_session_id.txt": [10001],
        "monarchmoney_csrf_token.txt": [10001],
        "plex_token.txt": [10001],
        "slack_app_token.txt": [10003],
        "slack_bot_token.txt": [10003],
        "redis_speedtest_password.txt": [10004],
    }
    for path in [Path(".env"), Path("dashboard/.env"), *folder.iterdir()]:
        if path.is_symlink() or not path.is_file():
            continue
        path.chmod(0o600)
        if path.name in readers:
            acl = ",".join(f"u:{uid}:r" for uid in readers[path.name])
            subprocess.run(["setfacl", "-m", acl, path], check=True)


if __name__ == "__main__":
    main()
