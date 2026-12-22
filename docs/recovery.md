# Backup and recovery

Before upgrades, record the deployed source revision, image IDs and digests, volume mappings and replica counts. Keep the previous images until verification passes. Back up `.env`, `dashboard/.env`, `secrets/`, Compose configuration and persistent data together. Keep a private inventory of archive locations and matching passphrases. A local copy supports rollback; recovery from host loss requires a separate copy and independent key storage.

## Read an encrypted backup

Use a private Bash session. Set `backup` to the selected archive directory and `key` to the matching passphrase file. The archives use GPG symmetric encryption over Zstandard compression. Verify the checksum manifest when provided.

```bash
set -euo pipefail
umask 077
backup=/path/to/backup-directory
key=/path/to/passphrase-file
if [[ -f "$backup/SHA256SUMS" ]]; then
  (cd "$backup" && sha256sum --check SHA256SUMS)
fi
unpack() {
  gpg --batch --quiet --no-symkey-cache --pinentry-mode loopback \
    --passphrase-file "$key" --decrypt "$backup/$1.gpg" | zstd -dq
}
```

Use `unpack source | tar -tf -` to inspect a source archive, substituting its actual basename. Extract trusted archives into fresh private directories or volumes, preserving numeric ownership, modes, ACLs and extended attributes. Keep secrets and role dumps out of logs. Test restores in isolation with outbound jobs disabled. Stop writers and preserve current data before switching volumes.

## Restore by service

**Applications:** Restore matching source, Compose files and private configuration. Rerun `python3 scripts/prepare_secrets.py` to apply [service permissions](security.md#permissions-and-networking). If using a Docker image archive, `unpack images | docker image load` restores tags on the recovery engine. For a stateless rollback, select the previous image in a Compose override and recreate only the affected services with `--no-build --pull never`.

**PostgreSQL and n8n:** Restore the database, `/home/node/.n8n` state and original encryption key from the same recovery point. Never downgrade n8n against a migrated database. For a physical backup, restore the cold data directory to a fresh volume using the matching PostgreSQL version. For logical dumps, use a fresh cluster with a distinct bootstrap superuser and an empty `postgres` database. Point the following commands at the isolated restore instance only:

```bash
unpack roles | psql -X -v ON_ERROR_STOP=1 -U restoreadmin -d postgres
unpack postgres-db | pg_restore -e -U restoreadmin -d postgres
unpack n8n-db | pg_restore -e -C -U restoreadmin -d postgres
```

Start PostgreSQL first. Compare table counts with the backup inventory, verify n8n readiness and confirm saved credentials decrypt before resuming workflows.

**Pi-hole and Plex:** Stop each service for a consistent backup of `etc-pihole/` or Plex `/config`. Restore into a clean directory and check the SQLite databases, using Plex's SQLite binary for its libraries. Back up NAS media separately. Confirm independent host DNS using the [Pi-hole guide](../PIHOLE_DNS_RECOVERY.md).

**Application volumes:** Fresh volumes inherit image ownership. For restored volumes, check these paths while their writers are stopped:

- `leetcode_activity_data`: restore the raw SQLite online backup as `leetcode.sqlite3` without stale WAL or SHM files. Use UID/GID `10001:10001`, directory mode 0700 and file mode 0600. Run `PRAGMA quick_check` before use.
- `container_status`: the collector regenerates the snapshot. Use `10005:10005`, directory mode 0755 and allow diagnostics to read the snapshot.
- `go_autocomplete_data`: restore the index and source datasets under `10006:10006`. Check available memory before rebuilding the full index.
- Redis holds disposable cache entries and can start empty.

## Verify recovery

Run `bash scripts/check_baseline.sh` and `python3 scripts/check_hardening.py`. From a LAN client, confirm DNS resolution, authenticated dashboard data and Plex playback. For the separate download server, follow the [media recovery guide](../media/README.md) and [VPN checks](../media/security-tests.md) before resuming jobs.
