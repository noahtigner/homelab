# Download server

Run these PowerShell commands from the repository root on the Dell. Docker Desktop must use Linux containers. [`compose.media.yml`](../compose.media.yml) defines Gluetun, qBittorrent, Radarr, Sonarr, Prowlarr, and Seerr in the `homelab-media` project. Gluetun runs NordVPN OpenVPN, its firewall, and its encrypted DNS resolver. qBittorrent shares that network namespace and binds BitTorrent to `tun0`. Gluetun publishes the qBittorrent Web UI on `127.0.0.1:8081`. Its control API listens on loopback inside the namespace. The Arr apps and Seerr use the ordinary Docker bridge. See the [Seerr guide](seerr.md) for its port 5055 and LAN firewall settings.

NordVPN says its standard servers support P2P. The country filter lets Gluetun fail over among candidates. The pinned images can be upgraded independently after a backup. [NordVPN P2P support](https://support.nordvpn.com/hc/en-us/articles/45840292778897-I-can-t-find-NordVPN-P2P-servers) · [Gluetun NordVPN options](https://github.com/qdm12/gluetun-wiki/blob/main/setup/providers/nordvpn.md) · [LinuxServer qBittorrent](https://docs.linuxserver.io/images/docker-qbittorrent/)

## Start the stack

With `.env.media` and the secrets already configured, start all six services:

```powershell
docker compose --env-file .env.media -f compose.media.yml up -d --wait --wait-timeout 180
```

Use the same project and environment file on an existing deployment. The named volumes and bind mounts carry over from the earlier split configuration. Sonarr and Radarr require working Synology mounts to start. When the NAS is offline, append `gluetun qbittorrent prowlarr seerr` to start the services that have local storage. Seerr needs the Arr services available to send requests.

Define this helper for the shorter commands in the rest of this guide:

```powershell
function media { docker compose --env-file .env.media -f compose.media.yml @args }
```

## Prepare a new deployment

1. Check the Docker context and free space. Record the host's public IPv4 and active routes with Windows NordVPN disconnected. If replacing a legacy container named `qbittorrent`, record its mounts too.

   ```powershell
   docker context show
   docker version
   Get-Volume -DriveLetter C
   Get-NetRoute -AddressFamily IPv4 -DestinationPrefix 0.0.0.0/0
   curl.exe -4fsS --max-time 10 https://api.ipify.org
   ```

2. Copy `.env.example` to `.env.media` if needed. Set `MEDIA_DOWNLOAD_DIR=C:/media/dl` and point `MEDIA_CONFIG_DIR` to the existing profile at `./qbittorrent/appdata`. Both directories must exist. Keep the in-container download path `/media/dl` so saved torrents still find their files. Before retiring a legacy container, account for any partial files at the old `/downloads/incomplete` path. Choose a local subdirectory of `/media/dl` if you use a separate incomplete-download folder. Set the NAS address, library subdirectories, and Arr service account IDs using the [Arr setup guide](arr.md).

3. Create `secrets/media` with access limited to the Windows operator and SYSTEM. In a private local editor save the Nord **service** username in `nord_user` and password in `nord_password`, one value per file, UTF-8 without BOM. These files mount only in Gluetun. The setup expects the existing qBittorrent profile and its saved Web UI password. The launcher refuses a missing profile or password. [NordVPN service credentials](https://support.nordvpn.com/hc/en-us/articles/19685514639633-How-to-find-your-service-credentials-for-manual-NordVPN-setup)

4. Free port 8081 before first startup. If replacing a legacy container, pause its torrents, stop it with `docker stop --time 60 qbittorrent`, and back up the stopped appdata directory to private local storage. Then validate Compose, pull the images, and refresh the NordVPN catalog before starting the stack.

   ```powershell
   media config --quiet
   media pull
   media run --rm --no-deps gluetun update -enduser -providers nordvpn
   media up -d --wait --wait-timeout 180
   media ps
   ```

   Before starting the application, its launcher applies tunnel binding, disables automatic port mappings and enforces Web UI authentication, CSRF protection and explicit hostnames. Existing credentials, queue settings and save paths remain in the profile. Leave torrents paused until the failure tests pass.

## Access

Open `http://127.0.0.1:8081` on the Dell and use the existing qBittorrent login. For a trusted LAN device with an authorized SSH key and an existing LAN-restricted SSH service on the Dell, run the following on that device and open the same loopback URL there. Check that the device cannot connect directly to the Dell's LAN address on port 8081. Docker Engine 28 or later is required for localhost publishing to exclude same-LAN peers on older affected configurations. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8081:127.0.0.1:8081 USER@DELL_LAN_IP
```

## Verify before resuming existing torrents

For the Windows VPN-off checks, use the [media security test runbook](security-tests.md). It covers host and Arr egress, tunnel binding, fail-closed behavior, DNS and IPv6 captures, native Windows torrent clients, and indexer connectivity.

1. **Restart, recreation and invalid credentials.** Repeat the exit, DNS and direct-interface checks across `media restart gluetun` and after the paired recreation. Keep a continuous probe running and compare each successful response to the VPN exit. A connection failure is acceptable during recovery. For the invalid-credential test use a separate Compose project with disposable secret files, no published ports and no live config or downloads. Start both services with a bounded wait. Require an explicit authentication rejection, unhealthy Gluetun and a qBittorrent container that never starts. A generic timeout alone is inconclusive.

2. **Authentication and persistence.** In a fresh browser session confirm login is required. An unauthenticated GET to `/api/v2/app/preferences` must be denied. Send an unexpected Host header to the same URL and verify rejection. Log in and confirm the Advanced network interface is `tun0`, authentication bypasses are off and automatic port mapping is disabled. Download a small official distribution torrent to `/media/dl`, verify its published checksum on the Dell and record the queue entry. Recreate both services. Verify the same authenticated settings, queue and completed file, then resume existing transfers. [Ubuntu alternative downloads](https://ubuntu.com/download/alternative-downloads)

## Maintenance and recovery

Gluetun stores the NordVPN endpoint catalog in the `gluetun-state` volume and refreshes it every 480 hours of uptime. If it repeatedly times out during the OpenVPN handshake, refresh the catalog manually with the updater command above while Gluetun is stopped. Recreate both services together afterwards. The health check allows up to two minutes of startup grace and can report healthy as soon as the tunnel is ready.

After changing versions, pull the reviewed tags and run `media up -d --force-recreate --wait gluetun qbittorrent`. Compose checks Gluetun health during startup. Docker restart policies also apply when the daemon returns. An engine restart does not replay Compose health ordering, so check both containers after a reboot. Docker Desktop must actually start. Verify its sign-in startup setting and schedule a reboot when convenient. Check the stack before resuming jobs and repeat the namespace and negative probes. For unattended operation verify recovery before anyone signs in. [Compose dependency ordering](https://docs.docker.com/compose/how-tos/startup-order/)

If startup stalls, use `media ps -a`, check the two secret files exist, verify TUN is present, and confirm the selected country has OpenVPN candidates. Inspect specific health status locally. Avoid sharing raw logs, full container inspection or the private profile. A bind error on 8081 usually means the old client is still running. If recovery fails, stop only the media project and preserve its bind mounts. Restore the private config backup before downgrading a migrated profile. Restarting the legacy client restores its original all-interface port bindings and routing.

### Dell verification on December 2, 2026

- The bundled NordVPN catalog was 986 days older than the updated data. The refreshed catalog restored production OpenVPN connectivity. The client shared Gluetun’s exit IP through `tun0`, and the Dell used a different exit IP.
- With `tun0` down, IPv4 requests through the default route and explicitly through `eth0` both timed out from a probe in the shared namespace. A DNS lookup also failed. The Dell stayed online with the same public IPv4 address.
- A short outbound capture on `eth0` during DNS and HTTPS requests showed OpenVPN transport and local Web UI responses, with zero DNS or IPv6 packets. The literal IPv6 connectivity probe failed.
- Invalid test credentials left Gluetun unhealthy and qBittorrent unstarted. The production Web UI loaded on localhost, denied anonymous API access, and rejected an unexpected Host header. A connection to the Dell’s LAN address failed when tested from the Dell.
- qBittorrent downloaded the Debian 13.8.0 netinst ISO and matched Debian’s published SHA-256. The ISO, queue entry, and tunnel binding survived paired recreation. A Compose restart restored the VPN and client.
- Docker Desktop is set to start at Windows sign-in. Both containers use `unless-stopped`. To test reboot recovery, reboot during a maintenance window, sign in, wait for Docker Desktop, then run `media ps` and repeat the exit-IP and Web UI access checks. Recovery before Windows sign-in remains unverified.

## Radarr, Sonarr, and Prowlarr

Use the [Arr setup guide](arr.md) to configure NAS imports, connect qBittorrent and Prowlarr, and maintain the three apps.
