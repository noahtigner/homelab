# Security and monitoring

Run commands from the repository root. See [dashboard access](../README.md#dashboard-access) for the login and certificate fingerprint, and [recovery](recovery.md) before changing persistent data.

## Credentials and certificates

Run `python3 scripts/prepare_secrets.py` as the deployment owner before first use and after editing credentials. It reads the root `.env`, prepares service-specific files and grants access by numeric UID. Recreate the affected containers to pick up replaced files. For example:

```sh
docker compose -f compose.dev.yml -f compose.pro.yml up -d --no-deps --force-recreate --wait api
```

- **Dashboard:** Traefik serves HTTPS on port 5173. The generated self-signed certificate lasts one year. To renew it or change `SERVER_IP`, securely back up and move the old `secrets/dashboard.crt` and `secrets/dashboard.key` pair aside, rerun preparation, then recreate Traefik. For an IP change, rebuild the dashboard and recreate services using that address. Verify the new fingerprint on clients.
- **Pi-hole:** After initial Pi-hole startup or CA rotation, rerun preparation to export the public CA to `secrets/tls/pihole.crt`. The API verifies `pi.hole` against it.
- **Synology:** Install only the trusted DSM export's `syno-ca-cert.pem` as `secrets/tls/synology.crt` (PEM, mode 0644). Keep the export and private keys outside the project. The API verifies the hostname `synology`. Check the NAS card after renewal.

Keep `.env` and `secrets/` out of Git. Only public certificates belong in `secrets/tls/`. Guest mode masks the display; anyone with the dashboard login can access the financial API.

## Permissions and networking

Check these identities before moving hosts. Traefik, n8n, Pi-hole and Plex use UID 1000 for service data, Redis and PostgreSQL use 999, and Cloudflared uses 65532. The API, diagnostics, Slack, speedtest, status collector and autocomplete use UIDs 10001 through 10006 respectively.

Set `DOCKER_SOCKET_GID` in `.env` to the host socket group reported by `stat -c %g /var/run/docker.sock`. Only the network-disabled status collector mounts the Docker socket. Its access still grants host-level authority. Diagnostics reads a snapshot of running names from a shared volume.

Keep DNS available to LAN clients over TCP and UDP. Restrict Pi-hole administration, dashboard access and Plex to intended clients. The API also needs to reach the host on TCP 443 and 32400. Recheck its application subnet after Docker network changes. Check router forwarding and Docker's IPv4 and IPv6 rules separately: published ports can bypass UFW. Plex uses host networking for discovery and a read-only media mount.

## Routine checks

Run `bash scripts/monitor.sh` manually or hourly from the deployment user's crontab using the script's absolute path. It checks services, container controls, disk space and certificate expiry. Failures go to the journal; the script does not restart services.

```sh
journalctl -t homelab-check --since yesterday
bash scripts/check_baseline.sh
python3 scripts/check_ingress.py
python3 scripts/check_hardening.py
```

After an Ubuntu upgrade, verify that Docker packages still have candidates from the [official Docker repository](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository) for the installed Ubuntu release. Review the proposed changes before running the install without `-s` during a maintenance window:

```sh
apt-cache policy docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo apt-get -s install --only-upgrade docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo ufw status verbose
sudo nft list ruleset
```

Docker restarts can interrupt DNS. Check [Pi-hole recovery](../PIHOLE_DNS_RECOVERY.md) if DNS fails. For image updates, review vendor advisories and migration requirements, scan the candidate images, and update the pinned tags and digests together. See [dependency maintenance](../README.md#dependency-maintenance) for application packages.
