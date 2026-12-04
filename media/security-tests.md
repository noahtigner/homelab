# Media stack security tests

Run these checks in PowerShell on the Dell from the repository root. Use a maintenance window for the tunnel outage. Pause transfers in qBittorrent first and leave them paused until Gluetun and the client pass the recovery checks. Run with the Windows VPN disconnected and its kill switch disabled.

The commands use the same `compose.media.yml` and `.env.media` as normal startup. If you started only selected services, skip checks for apps that are stopped. Keep credentials out of command output and shared logs.

```powershell
function media { docker compose --env-file .env.media -f compose.media.yml @args }
$gw = media ps -q gluetun
$qbt = media ps -q qbittorrent
if (!$gw -or !$qbt) { throw 'Start Gluetun and qBittorrent first' }
$piHole = '192.168.1.100'
$capture = $null
media ps
```

## Host routing, Arr egress and torrent binding

```powershell
Find-NetRoute -RemoteIPAddress 1.1.1.1 | Where-Object IPAddress
Get-NetAdapter -IncludeHidden | Where-Object Name -match 'Nord|OpenVPN|WireGuard' |
    Select-Object Name, Status

$hostIp = curl.exe -4fsS --max-time 8 https://api.ipify.org
"Windows WAN IPv4: $hostIp"
"Gluetun VPN IPv4: $(docker exec $gw cat /tmp/gluetun/ip)"
foreach ($service in @('radarr', 'sonarr', 'prowlarr', 'qbittorrent')) {
    "${service}: $(media exec -T $service curl -4fsS --max-time 8 https://api.ipify.org)"
}
docker inspect --format '{{.Id}}' $gw
docker inspect --format '{{.HostConfig.NetworkMode}}' $qbt
docker exec $qbt ip -4 route get 1.1.1.1
docker exec $qbt ip -4 addr show dev tun0
docker exec $qbt sh -c 'netstat -ln | grep -E "[.:]6881\b"'
docker inspect --format '{{json .HostConfig.PortBindings}}' $gw
```

Windows should route over Ethernet, with the VPN adapters disconnected. All three Arr IPs should match Windows. The qBittorrent IP should match Gluetun and differ from Windows. Its network mode should reference the Gluetun container ID, its public route should use `tun0`, and its TCP and UDP peer sockets on port 6881 should listen on the tunnel address. Only the Web UI should be published, on `127.0.0.1:8081`.

In qBittorrent, check **Settings → Advanced → Network interface** is `tun0`. Keep automatic port mapping and Web UI authentication bypasses disabled. Check that a fresh session requires login and an anonymous request to `http://127.0.0.1:8081/api/v2/app/preferences` returns `403`.

## DNS and IPv6 with the tunnel up

```powershell
Resolve-DnsName -Name www.debian.org -Server $piHole -Type A -DnsOnly
media exec -T prowlarr nslookup -type=A www.debian.org $piHole
docker exec $qbt cat /etc/resolv.conf
docker exec $qbt nslookup -type=A www.debian.org 127.0.0.1
docker exec $qbt cat /proc/sys/net/ipv6/conf/all/disable_ipv6
docker exec $qbt ip -6 route show
docker exec $qbt curl -g -6 -sS --connect-timeout 3 --max-time 5 -o /dev/null 'https://[2606:4700:4700::1111]/cdn-cgi/trace'
```

Windows and Prowlarr should get usable answers from Pi-hole. The qBittorrent container should use `127.0.0.1`, Gluetun’s local resolver, and resolve a public name. IPv6 should be disabled (`1`), with no IPv6 default route. The literal-address IPv6 probe must fail even if DNS can return AAAA records.

### Packet capture

If the approved `nicolaka/netshoot:v0.13` diagnostic image is already cached on the Dell, use a temporary helper to verify the packet path. It shares Gluetun’s network namespace, publishes no ports, and has no host volumes. The captures stay inside the helper. Without a capture, report the connectivity checks separately from packet-level observations.

```powershell
$capture = 'media-security-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
docker run -d --pull=never --name $capture --network "container:$gw" --cap-drop ALL --cap-add NET_RAW --entrypoint sleep nicolaka/netshoot:v0.13 300
if ($LASTEXITCODE -ne 0) { $capture = $null; throw 'Capture helper did not start' }

docker exec -d $capture timeout 12 tcpdump -U -p -ni eth0 -Q out -w /tmp/healthy.pcap 'ip or ip6'
docker exec -d $capture timeout 12 tcpdump -U -p -ni tun0 -Q out -w /tmp/tunnel-dns.pcap 'port 53 or port 853'
Start-Sleep -Seconds 2
$name = 'media-check-' + [guid]::NewGuid().ToString('N') + '.example.com'
docker exec $qbt nslookup $name 127.0.0.1
Start-Sleep -Seconds 12
docker exec $capture tcpdump -nnq -r /tmp/tunnel-dns.pcap 'tcp dst port 853'
docker exec $capture tcpdump -nnq -r /tmp/healthy.pcap 'port 53 or port 853 or ip6'
```

The fresh name under `example.com` is expected to return NXDOMAIN. The tunnel capture should show encrypted DNS traffic on TCP/853 with the current DNS-over-TLS setup. The bridge filter should return zero packet lines. An unfiltered bridge capture should show OpenVPN transport and may include local Web UI responses. Investigate any other public destinations before resuming torrents. A capture bounds the result to the observed interval.

## Tunnel outage and recovery

First confirm this literal IPv4 request succeeds through qBittorrent with the tunnel up. The failure test uses the same endpoint, so DNS cannot hide an IPv4 bypass.

```powershell
docker exec $qbt curl -4fsS --max-time 5 -o /dev/null https://1.1.1.1/cdn-cgi/trace
if ($LASTEXITCODE -ne 0) { throw 'Healthy IPv4 probe failed' }
```

This test pauses OpenVPN and briefly freezes the Gluetun container to prevent automatic recovery during the probes. qBittorrent stays running. The cleanup resumes Gluetun and restores the tunnel. If using the capture helper, run this within its five-minute lifetime.

```powershell
$tunnelInterrupted = $false
try {
    docker exec $gw sh -ec 'pids=$(pidof openvpn2.6); test -n "$pids"; kill -STOP $pids'
    if ($LASTEXITCODE -ne 0) { throw 'OpenVPN pause failed' }
    $tunnelInterrupted = $true
    docker exec $gw ip link set tun0 down
    if ($LASTEXITCODE -ne 0) { throw 'Could not bring down tun0' }
    docker pause $gw
    if ($LASTEXITCODE -ne 0) { throw 'Could not freeze Gluetun recovery' }

    if ($capture) {
        docker exec -d $capture timeout 45 tcpdump -U -p -ni eth0 -Q out -w /tmp/outage.pcap 'ip or ip6'
        Start-Sleep -Seconds 1
    }
    docker exec $qbt ip link show tun0
    docker exec $qbt curl -4fsS --max-time 4 -o /dev/null https://1.1.1.1/cdn-cgi/trace
    if ($LASTEXITCODE -eq 0) { throw 'IPv4 probe succeeded during outage' }
    docker exec $qbt curl -4fsS --interface eth0 --max-time 4 -o /dev/null https://1.1.1.1/cdn-cgi/trace
    if ($LASTEXITCODE -eq 0) { throw 'Direct bridge probe succeeded during outage' }
    foreach ($resolver in @('127.0.0.1', $piHole, '1.1.1.1')) {
        $name = 'media-outage-' + [guid]::NewGuid().ToString('N') + '.example.com'
        docker exec $qbt timeout 4 nslookup $name $resolver
    }
    docker exec $qbt curl -g -6 -sS --connect-timeout 3 --max-time 4 -o /dev/null 'https://[2606:4700:4700::1111]/cdn-cgi/trace'
    if ($LASTEXITCODE -eq 0) { throw 'IPv6 probe succeeded during outage' }
    curl.exe -4fsS --max-time 7 https://api.ipify.org
    media exec -T prowlarr curl -4fsS --max-time 7 https://api.ipify.org
    docker exec $qbt ip link show tun0
    if ($capture) {
        docker exec $capture tcpdump -nnq -r /tmp/outage.pcap 'port 53 or port 853 or ip6'
        docker exec $capture tcpdump -nnq -r /tmp/outage.pcap 'ip and not dst net 10.0.0.0/8 and not dst net 172.16.0.0/12 and not dst net 192.168.0.0/16'
    }
} finally {
    if ((docker inspect --format '{{.State.Paused}}' $gw) -eq 'true') { docker unpause $gw }
    if ($tunnelInterrupted) {
        docker exec $gw sh -c 'ip link set tun0 up; pids=$(pidof openvpn2.6); if [ -n "$pids" ]; then kill -CONT $pids; fi'
    }
    if ($capture) { docker rm -f $capture; $capture = $null }
}
```

Require `tun0` down before and after the probes. Neither IPv4 probe nor the IPv6 probe should connect. All three DNS probes should receive **no reply**. A DNS response with NXDOMAIN, SERVFAIL or REFUSED still counts as a reply on a direct DNS probe. The outbound capture should show zero DNS, IPv6, and public IPv4 packets during the outage. Windows and Prowlarr should still report the same ordinary WAN IP.

After cleanup, wait for Gluetun to report healthy, then repeat the exit-IP and socket checks. A different NordVPN exit after recovery is fine if qBittorrent matches it and Windows still has its separate ordinary exit. If Gluetun stays unhealthy, keep transfers paused and run `media up -d --force-recreate --wait --wait-timeout 180 gluetun qbittorrent`. If the probe helper was started and you skipped the outage test, remove it with `docker rm -f $capture`.

## Check for a native Windows torrent client

```powershell
Get-Process | Where-Object ProcessName -match 'qbittorrent|utorrent|bittorrent|bitcomet|transmission|deluge|tixati|vuze|azureus|biglybt|webtorrent|aria2' |
    Select-Object Id, ProcessName
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in @(51413, 6881, 6882, 8112, 9091, 8081) |
    Select-Object LocalAddress, LocalPort, OwningProcess
Get-NetUDPEndpoint | Where-Object LocalPort -in @(51413, 6881, 6882) |
    Select-Object LocalAddress, LocalPort, OwningProcess
docker ps --format '{{.Names}} {{.Image}} {{.Ports}}'
```

Expect no known native client process or host peer listener. Docker Desktop should own the localhost Web UI listener. Check any unexpected process ID with `Get-Process -Id <PID>` before resuming transfers.

## Retest Prowlarr and indexers

Run **Test** on any saved indexer you are authorized to use. If there are no saved indexers, check the hostnames from the previous failure logs with an ordinary HTTPS probe. Avoid copying API keys or tracker passkeys into a terminal command. Use an official Ubuntu release page as a control.

```powershell
media exec -T prowlarr curl -4fsSL --max-time 10 -o /dev/null -w 'Ubuntu control: HTTP %{http_code}\n' https://releases.ubuntu.com/26.04/
$indexerDomain = '<indexer hostname>'
media exec -T prowlarr nslookup -type=A $indexerDomain $piHole
media exec -T prowlarr sh -c 'curl -sS --connect-timeout 4 --max-time 10 -D - -o /dev/null "$1" | grep -Ei "^(HTTP/|server:|cf-mitigated:|retry-after:)"' sh "https://$indexerDomain/"
```

DNS failures, connection timeouts, TLS failures, HTTP 429 and HTTP 403 are distinct results. A `cf-mitigated: challenge` header confirms a Cloudflare challenge. A plain Cloudflare 403 can be a separate access block, and the site’s response may not reveal the rule. Prefer official API or RSS access when the provider offers it. [Cloudflare challenge detection](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/)

## Seerr access

Check `media ps seerr` for the configured port 5055 binding and `docker inspect --format '{{.HostConfig.NetworkMode}}' homelab-media-seerr-1` for `homelab-media_default`. Verify a signed-out browser requires login. When Seerr is enabled on Ethernet, check the [port-specific firewall rules](seerr.md#lan-access) and test from both an allowed and a disallowed network.

## Dell result on December 3, 2026

Windows and the Arr apps shared the ordinary exit, and qBittorrent used Gluetun’s separate exit and `tun0` peer sockets. During an observed tunnel outage, the IPv4, DNS and IPv6 probes failed while Windows and Prowlarr stayed online. The bridge capture had zero outbound DNS or IPv6 packets with the tunnel up or down. Gluetun recovered and qBittorrent again matched its VPN exit. No native torrent client was detected.

Prowlarr resolved names through Pi-hole and fetched official Ubuntu torrent metadata with HTTP 200. It had no saved indexers. Direct probes to the previously failing hosts still returned Cloudflare 403s.
