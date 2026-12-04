# Radarr, Sonarr and Prowlarr

The Arr overlay joins the existing `homelab-media` project on the Dell. Each app uses Docker’s normal bridge networking. Radarr and Sonarr reach qBittorrent at `http://gluetun:8081`. Only qBittorrent shares Gluetun’s network namespace. The apps' databases live in separate local Docker volumes. Plex continues to read its existing Synology library.

## Paths and ports

| Service | Dell Web UI | Local downloads | Synology library |
| --- | --- | --- | --- |
| Radarr | `http://127.0.0.1:7878` | `/media/dl` (read-only) | `/movies` (movie directory) |
| Sonarr | `http://127.0.0.1:8989` | `/media/dl` (read-only) | `/tv` (TV directory) |
| Prowlarr | `http://127.0.0.1:9696` | — | — |
| qBittorrent | `http://127.0.0.1:8081` | `/media/dl` (read/write) | — |

On the Dell, `/media/dl` maps to `C:\media\dl`. Each Arr movie or TV container sees only its own NAS subdirectory through Docker’s volume subpath support. The NAS export must permit the Dell’s NFS client and the configured UID/GID to read and write those directories. For NFSv3 with `sec=sys`, add an export rule for the Dell’s IPv4 address and scope the Synology service account’s filesystem access to the two libraries. Set `MEDIA_ARR_UID` and `MEDIA_ARR_GID` to that account’s numeric IDs. Use root squash and permit non-privileged client ports if Docker Desktop requires them. The NFS volume uses a hard mount. If Docker cannot mount the export or find the configured subdirectory, the affected container fails to start. During an outage, I/O in a running app can wait for the NAS to return. Docker never falls back to writing to a Windows directory. [Synology NFS permissions](https://kb.synology.com/en-global/DSM/help/DSM/AdminCenter/file_share_privilege_nfs) · [Docker Compose mount options](https://docs.docker.com/reference/compose-file/services/#volumes)

## Start and secure the apps

Start only the new services from the checkout root in PowerShell. The three apps can be configured while NAS access is being set up.

```powershell
function arr { docker compose --env-file .env.media -f compose.media.yml -f compose.media.arr.yml @args }
arr config --quiet
arr pull radarr sonarr prowlarr
arr up -d --no-deps radarr sonarr prowlarr
arr ps
```

Open each app locally on the Dell. For a new install, complete its first-run form with **Forms** authentication and **Authentication Required: Enabled**. Choose strong, unique passwords. The Dell deployment uses the username `admin` and a unique password for each app, initially stored in the protected `secrets/media/<app>_ui_password` files. Test in a private browser window and confirm that anonymous API requests are denied. Keep API keys in the apps' local configuration and your password manager. [Radarr settings](https://wiki.servarr.com/radarr/settings) · [Sonarr settings](https://wiki.servarr.com/sonarr/settings) · [Prowlarr settings](https://wiki.servarr.com/prowlarr/settings)

Once the Dell can mount the Synology media export, add the NAS address, export and case-sensitive movie and TV subdirectories to `.env.media`. See `.env.example` for the variable names. Include the NAS overlay when starting or upgrading Radarr and Sonarr after this point.

```powershell
function arr { docker compose --env-file .env.media -f compose.media.yml -f compose.media.arr.yml -f compose.media.nas.yml @args }
arr config --quiet
arr up -d --no-deps radarr sonarr
```

For future remote administration from a trusted LAN client, use the SSH approach in the media runbook once an authorized SSH service exists on the Dell. Add these forwards to the same SSH session. The Docker Engine on the Dell must be at least 28 for the localhost publishing fix. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:7878:127.0.0.1:7878 -L 127.0.0.1:8989:127.0.0.1:8989 -L 127.0.0.1:9696:127.0.0.1:9696 USER@DELL_LAN_IP
```

## Set up imports

1. In qBittorrent, create categories `radarr` and `sonarr` without changing existing torrents. You can leave the category save paths blank to inherit `/media/dl`.
2. In Radarr and Sonarr, open **Settings → Download Clients**. Add qBittorrent with host `gluetun`, port `8081`, and its existing Web UI login. Use the matching category. Test and save. Enable completed download handling and turn off **Remove Completed** and **Remove Failed** on both clients. Use the same path in all apps and leave Remote Path Mappings empty. [Radarr download client settings](https://wiki.servarr.com/radarr/settings#download-clients) · [Sonarr download client settings](https://wiki.servarr.com/sonarr/settings#download-clients)
3. Test a real write to a disposable directory on each mounted library as the Arr UID/GID. A successful NFS mount only confirms access at the export level. Once the test passes, add `/movies` in Radarr and `/tv` in Sonarr under **Media Management**. Enable renaming for new imports. Use movie folders named `Movie Title (Year)` and TV files named `Series Title - S01E01 - Episode Title`, with season folders. Turn off hardlinks and disable importing extra files unless you need and approve a specific extension. Imports cross filesystems and use copies. The read-only downloads mount also protects torrents and their files from removal by the Arr apps. [Plex movie naming](https://support.plex.tv/articles/naming-and-organizing-your-movie-media-files/) · [Plex TV naming](https://support.plex.tv/articles/naming-and-organizing-your-tv-show-files/)
4. Create a basic **1080p** profile per app. Allow 1080p WEB and BluRay tiers, leave upgrades off, and keep remux tiers disabled. Under **Quality**, start with maximums near **100 MB/min for movies** and **70 MB/min for TV** (about 12 GB for two hours and 3.2 GB for 45 minutes). Adjust after reviewing typical files. Import existing library entries with monitoring and missing-item searches off. Enable them per title when you want new downloads.

## Organize existing TV seasons for Library Import

Use [`organize-tv-seasons.ps1`](../scripts/organize-tv-seasons.ps1) from PowerShell 7 on the Dell when existing folders are named like `Show (Year) S01` directly under the TV root. Its default root is `\\DS923Plus\media\tv`. It moves whole season folders. It leaves the episode filenames, Plex settings, and Sonarr catalog alone.

```powershell
$plan = Join-Path $env:TEMP "sonarr-season-plan-$(Get-Date -Format yyyyMMdd-HHmmss).csv"
.\scripts\organize-tv-seasons.ps1 -PlanPath $plan
```

Review the CSV before applying. The paths starting with `.\` are relative to the TV root. **Ready** means the script found a candidate without an obvious conflict. **Review** identifies details to resolve, such as inconsistent years, season numbers, or destinations. Correct a proposed `Destination` if needed, keeping the format `.\Series Title (Year)\Season 01` and the original season number. **Blocked** rows need the underlying conflict fixed and a new preview. Enter `yes` in `Approve` for the seasons you want to move. Folders outside the recognized naming pattern stay in place.

Keep automatic Plex trash emptying off during the migration. Apply one complete show at a time, then verify the expected match, playback and watch state in Plex before importing that show in Sonarr.

```powershell
.\scripts\organize-tv-seasons.ps1 -Mode Apply -PlanPath $plan -Series 'Game of Thrones (2011)'
```

Apply rechecks every approved path in the selected show before moving anything. Existing destination folders cause the batch to stop, including when they appear after the preview. Keep the local JSONL rollback journal printed by apply. If the batch stops partway through, or Plex results are wrong, reverse the recorded moves before making further library changes.

```powershell
.\scripts\organize-tv-seasons.ps1 -Mode Rollback -JournalPath 'C:\path\to\sonarr-season-moves.jsonl'
```

Rollback restores season folder paths in reverse order and stops on conflicting paths. It can leave the empty series folder created by apply.

## Connect Prowlarr

In **Settings → Apps**, add Radarr and Sonarr. Set the Prowlarr server to `http://prowlarr:9696`. Use `http://radarr:7878` and `http://sonarr:8989` as the corresponding app URLs. Copy each app’s API key from its **Settings → General** into the corresponding Prowlarr entry and use **Test**. Choose **Full Sync** if you want Prowlarr to enforce its sync profile centrally.

Before adding indexers, set the Prowlarr sync profile to allow interactive search and disable RSS and automatic search. Add only authorized indexers under **Indexers → Add Indexer**, select that profile and test each entry. The Arr apps can then run a manual interactive search for a single approved release. [Prowlarr sync profiles](https://wiki.servarr.com/prowlarr/settings#sync-profiles)

## Test and recover

Use the [media security test runbook](security-tests.md) to verify Arr egress, Pi-hole reachability, indexer HTTP results, and continued qBittorrent isolation after Arr changes.

- For an authorized release or local sample, create one test movie and one test TV entry. Check the category, intended path, imported name, file readability as the configured Arr UID/GID, and that the source file remains available for seeding. Scan only the corresponding Plex library when you want Plex to pick up the import.
- To simulate an unavailable NAS without interrupting Plex, test a separate Compose project against an unavailable export while keeping its configuration volumes disposable. The affected containers should fail at volume mount. A live NAS outage can block I/O on the hard mount. Restore connectivity and verify the export before retrying. If export settings change, stop and remove the affected containers, remove only the unused `homelab-media_nas-media` volume, then recreate Radarr and Sonarr with the NAS overlay. The volume object stores the mount options. Preserve the configuration volumes.
- Confirm Docker Desktop starts after Windows sign-in. Check `arr ps`, make sure the root folders are available, and repeat the existing Gluetun failure test during a maintenance window. Avoid running the outage test while an import is in progress.

### Deployment checks on the Dell

- All three apps started on localhost. Form logins succeeded, anonymous API requests returned 401, and the Dell’s LAN address did not respond on the three management ports. The app settings survived restart or recreation. Radarr and Sonarr passed their qBittorrent connection tests with separate categories. Prowlarr passed both application tests. No external indexers were added.
- In a disposable project, Radarr and Sonarr copied and renamed a sample video on separate library mounts. The copies matched the source hash and the sources remained readable. A separate startup test against a nonexistent NFS export failed at mount time.
- Production mounted the two Synology subdirectories after the NFS rule was added. The UID/GID 1000 write test was denied. Production library roots, NAS imports and Plex indexing are pending verified write access for the service account.
- With the Arr apps running, qBittorrent used Gluetun’s exit IP. A short bridge capture during requests showed zero direct DNS or IPv6 packets. During a simulated tunnel outage, IPv4 requests through the default route and through `eth0` failed. The host and Radarr remained online. Reconnection recovered with the `Standard VPN servers` category set in the Dell’s `.env.media`.

## Back up, update or roll back

- Use **System → Backup** in each app, then download the ZIP to protected local storage. The archives contain database settings and secrets. Keep each ZIP with its app name and image version. Restore with **System → Backup → Restore** on the corresponding version.
- To update, back up the three apps, change the pins in the overlay, and run `arr pull radarr sonarr prowlarr` and `arr up -d --no-deps radarr sonarr prowlarr`. Retest authentication, root folder access and integrations.
- To roll back an update, restore the previous image pins and the corresponding backups. To remove the Arr services from use, run `arr stop radarr sonarr prowlarr`. qBittorrent and Gluetun remain available. Avoid `down -v` and `--remove-orphans` when operating this shared project.

[LinuxServer Radarr](https://docs.linuxserver.io/images/docker-radarr/) · [LinuxServer Sonarr](https://docs.linuxserver.io/images/docker-sonarr/) · [LinuxServer Prowlarr](https://docs.linuxserver.io/images/docker-prowlarr/)
