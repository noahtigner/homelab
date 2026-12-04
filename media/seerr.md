# Seerr on the Dell

Seerr runs from the official `ghcr.io/seerr-team/seerr:v3.5.2` image in `compose.media.yml`. Its local `seerr-config` Docker volume stores SQLite, settings, users, and requests. Seerr uses the ordinary media bridge and talks to the Arr APIs by service name. [Seerr Docker installation](https://docs.seerr.dev/getting-started/docker/)

## Set up and connect

Start Seerr from the repository root with the default localhost binding:

```powershell
function media { docker compose --env-file .env.media -f compose.media.yml @args }
media up -d --no-deps --wait seerr
```

1. Open `http://127.0.0.1:5055` on the Dell. Choose **Sign In with Plex** and authorize Seerr as the Plex server owner.
2. Choose the Plex server on the mini PC. If discovery fails, enter `192.168.1.100`, port `32400` and the local connection settings. Sync Plex libraries and select the movie and TV libraries you want Seerr to recognize.
3. In **Settings → Services**, add the two servers below. Use each app’s API key from **Settings → General → Security**. Test each server and use **HD-1080p** as the default. Leave **4K Server** off for these shared instances. Keep **Enable Automatic Search** off during setup. Enable season folders for Sonarr.

   | Service | Hostname and port | Root      |
   | ------- | ----------------- | --------- |
   | Radarr  | `radarr:7878`     | `/movies` |
   | Sonarr  | `sonarr:8989`     | `/tv`     |

4. Complete the wizard. Keep Plex authentication enabled and leave automatic approvals and Plex watchlist auto-requests off. Review user permissions before granting access to other people. Verify a signed-out browser cannot access requests or settings. The public health endpoint is available for Docker’s health check.

[Plex settings](https://docs.seerr.dev/using-seerr/settings/mediaserver/#plex-settings) · [Arr service settings](https://docs.seerr.dev/using-seerr/settings/services/) · [User permissions](https://docs.seerr.dev/using-seerr/settings/users/)

## LAN access

Complete Plex setup on localhost first. On the Dell, limit IPv4 TCP port `5055` at `192.168.1.103` to `192.168.1.0/24` before publishing on Ethernet. In an administrator PowerShell window, use two named rules scoped to the Docker Desktop backend. The block rule covers the IPv4 ranges outside the subnet so a broad Docker allow rule cannot widen this listener’s access. These addresses describe the Dell’s current LAN. Recheck them if its DHCP address or subnet changes.

```powershell
$common = @{
    Direction = 'Inbound'
    Protocol = 'TCP'
    LocalAddress = '192.168.1.103'
    LocalPort = 5055
    Profile = 'Any'
    Program = 'C:\Program Files\Docker\Docker\resources\com.docker.backend.exe'
}
New-NetFirewallRule @common -Name 'Homelab-Seerr-Block-Outside-LAN' -DisplayName 'Homelab Seerr - block outside local subnet' -Action Block -RemoteAddress @('0.0.0.0-192.168.0.255', '192.168.2.0-255.255.255.255')
New-NetFirewallRule @common -Name 'Homelab-Seerr-Allow-LAN' -DisplayName 'Homelab Seerr - allow local subnet' -Action Allow -RemoteAddress '192.168.1.0/24'
```

Verify both rules appear in the active policy. Set `MEDIA_SEERR_BIND_IP=192.168.1.103` in `.env.media`, then run `media up -d --no-deps --wait seerr`. Test `http://192.168.1.103:5055` from a second LAN device and check that Seerr asks for Plex sign-in. If you have a device on a routed network outside the subnet, test that it cannot connect. Keep router port forwards and reverse proxies off for this service. Set `MEDIA_SEERR_BIND_IP=127.0.0.1` and reapply the service to return to local access. [Docker Desktop port publishing](https://docs.docker.com/desktop/features/networking/#how-exposed-ports-work) · [Windows Firewall rules](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule)

### Dell firewall conflict

The Dell uses the Windows **Public** Ethernet profile. An explicit Docker Desktop Backend rule blocks inbound TCP on every port on that profile, even when a port-specific allow rule exists. If Seerr works from the Dell and times out from the LAN, narrow that TCP block to exclude port 5055 after confirming the two Seerr rules above are enabled. Add a guard for other local addresses first. The existing Seerr deny rule still blocks clients outside `192.168.1.0/24` at the published address. [Windows Firewall rule precedence](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules#rule-precedence-for-inbound-and-outbound-rules)

Paste the whole block into an Administrator PowerShell window on the Dell. The guard uses address ranges because Windows Firewall rejects the IPv6 prefix `::/0`. The IPv6 range covers unicast destinations other than the unspecified and loopback addresses. [Windows Firewall address formats](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule#-localaddress)

```powershell
. {
    $dockerExe = 'C:\Program Files\Docker\Docker\resources\com.docker.backend.exe'
    $publicBlock = @(Get-NetFirewallRule -PolicyStore PersistentStore -DisplayName 'Docker Desktop Backend' |
        Where-Object {
            $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and
            $_.Action -eq 'Block' -and $_.Profile -eq 'Public' -and
            ($_ | Get-NetFirewallApplicationFilter).Program -ieq $dockerExe
        } | Get-NetFirewallPortFilter | Where-Object { $_.Protocol -in 'TCP', '6' })
    if ($publicBlock.Count -ne 1) { throw 'Expected one Public TCP block for Docker Desktop.' }

    $guard = @{
        Name         = 'Homelab-Seerr-Block-Other-Addresses'
        Direction    = 'Inbound'
        Action       = 'Block'
        Profile      = 'Public'
        Program      = $dockerExe
        Protocol     = 'TCP'
        LocalPort    = 5055
        LocalAddress = @('0.0.0.0-192.168.1.102', '192.168.1.104-255.255.255.255',
                         '::2-feff:ffff:ffff:ffff:ffff:ffff:ffff:ffff')
        ErrorAction  = 'Stop'
    }
    if (Get-NetFirewallRule -Name $guard.Name -ErrorAction SilentlyContinue) {
        Set-NetFirewallRule @guard -Enabled True
    } else {
        New-NetFirewallRule @guard -DisplayName 'Homelab Seerr - block on other addresses'
    }

    $publicBlock | Set-NetFirewallPortFilter -LocalPort @('0-5054', '5056-65535') -ErrorAction Stop
}
```

Retest from a second device on the LAN. The change applies immediately. To restore the original Public TCP block, run `$publicBlock | Set-NetFirewallPortFilter -LocalPort Any` in the same administrator window. Recheck the Docker rule after an update if LAN access stops working again.

## Quality, import, and seeding audit

- **1080p default.** Both current `HD-1080p` profiles allow WEB-DL, WEBRip, and Blu-ray 1080p, with upgrades off. The audited caps are 100 MB/min for Radarr and 70 MB/min for Sonarr. Keep these as defaults for newly requested titles. Existing library assignments stay as recorded in the Arr apps.
- **4K by request.** The current `Ultra-HD` profiles have no finite caps on the audited 2160p WEB and Blu-ray quality definitions. Radarr’s profile also permits remuxes. If you later add a conservative 4K option, start with 2160p WEB and Blu-ray encodes, keep remux and upgrades off, and consider caps of 200 MB/min for movies and 150 MB/min for TV. These are roughly 24 GB for two hours and 6.75 GB for 45 minutes. Review the **Quality Definitions** changes before applying them because those limits are shared across profiles within each app. Seerr can select a profile per request when you keep one copy of a title.
- **Imports and names.** Both apps have completed download handling and renaming enabled. They read downloads from the Dell, then copy to their own writable Synology subdirectories. Extra-file importing and hardlinks are off. Radarr uses `Title (Year)` for the folder and filename, and Sonarr uses `Series Title - SxxExx - Episode Title`.
- **Retention and seeding.** Both Arr clients retain completed and failed downloads in qBittorrent. A NAS import leaves a local copy for seeding. The audited qBittorrent queue had 19 completed Arr torrents in `queuedUP` with **Maximum active uploads** set to `0`. If you want them to seed, review **qBittorrent → Settings → BitTorrent → Torrent Queueing** and choose a positive upload-slot count that fits your total active torrent limit. Keep removal manual until you confirm the NAS copy and any tracker seed-time or ratio requirements.

No existing quality profiles, catalog assignments, seeding limits, or library media files were changed in this phase. [Seerr profile selection](https://docs.seerr.dev/using-seerr/settings/services/) · [qBittorrent queue settings](https://github.com/qbittorrent/qBittorrent/blob/release-5.3.1/src/gui/optionsdialog.ui#L3015-L3033)

The live audit found 49 completed Sonarr import records on the NAS. The most recent checked episode had the configured name, and both its NAS copy and local download were readable. Radarr had no completed-download import records. A disposable Radarr instance copied a sample onto the real NAS using the production naming format, verified an identical SHA-256, and cleaned up the test copy.

## Backup, restore, and reboot recovery

Keep backups outside the checkout in a protected location. Seerr’s settings and database contain Plex credentials, Arr API keys, users, and request history. Back up both together while Seerr is stopped:

```powershell
$backup = (Resolve-Path 'C:\path\to\private-backups').Path
$archive = "seerr-$(Get-Date -Format yyyyMMdd-HHmmss).tar.gz"
$image = 'ghcr.io/seerr-team/seerr:v3.5.2'
media stop seerr
try {
    docker run --rm --network none --user 0:0 --entrypoint tar --mount 'type=volume,src=homelab-media_seerr-config,dst=/data,readonly' --mount "type=bind,src=$backup,dst=/backup" $image -czf "/backup/$archive" -C /data .
    if ($LASTEXITCODE -ne 0) { throw 'Seerr backup failed' }
    Get-FileHash -Algorithm SHA256 (Join-Path $backup $archive)
} finally {
    media up -d --no-deps --wait seerr
}
```

Test an archive by extracting it into a fresh Docker volume with the same image and checking for `settings.json` and `db/db.sqlite3`. For a real restore, stop Seerr, preserve a verified backup of its current volume, and point the `seerr-config` volume at a fresh volume restored from the chosen archive. Restore the matching image version first, then check Plex login, the libraries, and both Arr connections before upgrading. Keep the previous volume until the restore passes.

The backup and restore test used disposable volumes. The restored settings were readable as the Seerr application user, and SQLite passed `PRAGMA integrity_check`.

Use **System → Backup** in Radarr, Sonarr, and Prowlarr. Back up the qBittorrent appdata while its container is stopped, including the torrent and resume files. Keep the Compose file, environment values, and credential files in your normal protected recovery storage.

Docker Desktop is configured to launch at Windows sign-in, and the containers use `unless-stopped`. This provides recovery after sign-in. A fully unattended reboot before Windows sign-in remains unverified. During a planned reboot, confirm Docker starts, Gluetun becomes healthy, qBittorrent exits through Gluetun, the NAS roots are reachable, and Seerr answers and can see Plex and both Arr apps. [Seerr backups](https://docs.seerr.dev/using-seerr/backups/) · [Media security tests](security-tests.md)
