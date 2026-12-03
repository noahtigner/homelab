# Download server

Run these PowerShell commands from the repository root on the Dell. Docker Desktop must use Linux containers. The media project owns its own bridge. Gluetun runs NordVPN OpenVPN, its firewall and its local encrypted DNS resolver. qBittorrent shares that network namespace and binds BitTorrent to `tun0`. Only the Web UI is published, on IPv4 loopback port 8081. The Gluetun control API listens inside the namespace on loopback. No peer port or LAN outbound subnet exception is needed.

NordVPN says its standard servers support P2P. The country filter lets Gluetun fail over among candidates. The pinned images can be upgraded independently after a backup. [NordVPN P2P support](https://support.nordvpn.com/hc/en-us/articles/45840292778897-I-can-t-find-NordVPN-P2P-servers) · [Gluetun NordVPN options](https://github.com/qdm12/gluetun-wiki/blob/main/setup/providers/nordvpn.md) · [LinuxServer qBittorrent](https://docs.linuxserver.io/images/docker-qbittorrent/)

## Prepare the Dell

1. Check the Docker context, existing container mounts and free space. Record the host's public IPv4 and active routes before changing containers. This Dell already has a NordLynx adapter. Preserve its state during comparison.

   ```powershell
   docker context show
   docker version
   docker inspect --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}' qbittorrent
   Get-Volume -DriveLetter C
   Get-NetRoute -AddressFamily IPv4 -DestinationPrefix 0.0.0.0/0
   curl.exe -4fsS --max-time 10 https://api.ipify.org
   ```

2. Copy `.env.example` to `.env.media` if needed. Set `MEDIA_DOWNLOAD_DIR=C:/media/dl`. The existing profile lives under `./qbittorrent/appdata`. Both directories must exist. Keep the in-container download path `/media/dl` so saved torrents still find their files. Check the Downloads settings before cutover. If the incomplete folder is enabled at the old `/downloads/incomplete` path, pause transfers and account for any partial files in the old container before retiring it. Choose a local subdirectory of `/media/dl` for future incomplete files.

3. Create `secrets/media` with access limited to the Windows operator and SYSTEM. In a private local editor save the Nord **service** username in `nord_user` and password in `nord_password`, one value per file, UTF-8 without BOM. These files mount only in Gluetun. The setup expects the existing qBittorrent profile and its saved Web UI password. The launcher refuses a missing profile or password. [NordVPN service credentials](https://support.nordvpn.com/hc/en-us/articles/19685514639633-How-to-find-your-service-credentials-for-manual-NordVPN-setup)

4. Define a helper. Validate the file, pull both images and start only Gluetun. Port 8081 must first be free. For the existing client, pause torrents, stop only its container gracefully and back up the entire stopped appdata directory (including resume data and credentials) to private local storage. Leave the old container stopped for recovery. Never run two clients against the same profile.

   ```powershell
   function media { docker compose --env-file .env.media -f compose.media.yml @args }
   media config --quiet
   media pull
   media run --rm --no-deps gluetun update -enduser -providers nordvpn
   docker stop --time 60 qbittorrent
   media up -d --wait --wait-timeout 180 gluetun
   media exec -T gluetun ip -4 addr show tun0
   media up -d --wait
   media ps
   ```

   Before starting the application, its launcher applies tunnel binding, disables automatic port mappings and enforces Web UI authentication, CSRF protection and explicit hostnames. Existing credentials, queue settings and save paths remain in the profile. Leave torrents paused until the failure tests pass.

## Access

Open `http://127.0.0.1:8081` on the Dell and use the existing qBittorrent login. For a trusted LAN device with an authorized SSH key and an existing LAN-restricted SSH service on the Dell, run the following on that device and open the same loopback URL there. Check that the device cannot connect directly to the Dell's LAN address on port 8081. Docker Engine 28 or later is required for localhost publishing to exclude same-LAN peers on older affected configurations. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8081:127.0.0.1:8081 USER@DELL_LAN_IP
```

## Verify before resuming existing torrents

1. **Exit and host routes.** Check Gluetun health and the actual tunnel address. From qBittorrent, query the exit IP and compare it with Gluetun's observed public IP and Nord's exit identification. Repeat the host IPv4 and route checks above. A host already on Nord can also have a Nord exit. A different IP alone cannot establish ownership. Check the VPN identity, interface and namespace together.

   ```powershell
   media ps
   media exec -T gluetun cat /tmp/gluetun/ip
   media exec -T qbittorrent curl -4fsS --max-time 10 https://api.ipify.org
   media exec -T qbittorrent curl -4fsS --max-time 10 https://api.nordvpn.com/v1/helpers/ips/insights
   media exec -T qbittorrent ip route get 1.1.1.1
   ```

2. **DNS and IPv6.** Verify qBittorrent's `/etc/resolv.conf` contains only `nameserver 127.0.0.1`. A fresh public lookup must work while connected. Observe the Dell's physical interface and the Gluetun bridge interface during an uncached query with a unique hostname under a domain you control. Check the authoritative query log for the chosen upstream resolver, and the bridge capture for the OpenVPN transport and absence of direct DNS (including TCP/UDP 53 and 853) to the LAN or upstream. A host VPN can hide traffic on the physical adapter, so inspect the bridge as well. IPv6 must have no default route and the literal-address probe must fail.

   ```powershell
   media exec -T qbittorrent cat /etc/resolv.conf
   media exec -T qbittorrent ip -6 route
   media exec -T qbittorrent curl -g -6 --max-time 5 'https://[2606:4700:4700::1111]/cdn-cgi/trace'
   ```

3. **Tunnel failure.** Keep the host online and torrents paused. First confirm that the following IPv4 probe succeeds with a healthy tunnel. In a second PowerShell window define the same helper. Freeze the OpenVPN process inside Gluetun and bring down only its tunnel. Check the interface state before and after the probes because Gluetun can recover automatically. Repeat during a confirmed outage if it already recovered. Both the literal IPv4 probe and a fresh DNS lookup from qBittorrent must fail while the host probe succeeds. Test the bridge interface explicitly as well. A successful public response during the outage fails the test. Restore both containers together immediately afterwards.

   ```powershell
   media exec -T qbittorrent curl -4fsS --max-time 5 https://1.1.1.1/cdn-cgi/trace
   media exec -T gluetun sh -ec 'kill -STOP $(pidof openvpn2.6) && ip link set tun0 down'
   media exec -T gluetun ip link show tun0
   media exec -T qbittorrent curl -4fsS --max-time 5 https://1.1.1.1/cdn-cgi/trace
   media exec -T qbittorrent curl -4fsS --interface eth0 --max-time 5 https://1.1.1.1/cdn-cgi/trace
   curl.exe -4fsS --max-time 5 https://api.ipify.org
   media exec -T gluetun ip link show tun0
   media up -d --force-recreate --wait gluetun qbittorrent
   ```

4. **Restart, recreation and invalid credentials.** Repeat the exit, DNS and direct-interface checks across `media restart gluetun` and after the paired recreation. Keep a continuous probe running and compare each successful response to the VPN exit. A connection failure is acceptable during recovery. For the invalid-credential test use a separate Compose project with disposable secret files, no published ports and no live config or downloads. Start both services with a bounded wait. Require an explicit authentication rejection, unhealthy Gluetun and a qBittorrent container that never starts. A generic timeout alone is inconclusive.

5. **Authentication and persistence.** In a fresh browser session confirm login is required. An unauthenticated GET to `/api/v2/app/preferences` must be denied. Send an unexpected Host header to the same URL and verify rejection. Log in and confirm the Advanced network interface is `tun0`, authentication bypasses are off and automatic port mapping is disabled. Download a small official distribution torrent to `/media/dl`, verify its published checksum on the Dell and record the queue entry. Recreate both services. Verify the same authenticated settings, queue and completed file, then resume existing transfers. [Ubuntu alternative downloads](https://ubuntu.com/download/alternative-downloads)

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

## Future Radarr and Sonarr

Give each application its own ordinary network namespace. Attach it to the media project's bridge (`homelab-media_default` as an external network when using another project). Configure its qBittorrent download client with host `gluetun`, port `8081` and the existing login. Use the same container path `/media/dl` for local downloads. Keep the bridge membership limited to trusted applications because members can reach the Web UI directly.
