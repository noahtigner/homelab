#!/usr/bin/env bash
# Called by the deployment user's cron; only failures go to the journal.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
failed=0
check() {
  local label=$1
  shift
  if ! timeout 120 "$@" >/dev/null 2>&1; then
    logger -t homelab-check -p user.warning -- "$label"
    echo "$label" >&2
    failed=1
  fi
}

check 'Service check failed: bash scripts/check_baseline.sh' bash scripts/check_baseline.sh
check 'Container controls changed: python3 scripts/check_hardening.py' python3 scripts/check_hardening.py
for cert in secrets/dashboard.crt etc-pihole/tls.crt secrets/tls/synology.crt; do
  check "Certificate missing or expires within seven days: $cert" openssl x509 -in "$cert" -noout -checkend 604800
done
check 'Pi-hole CA changed: run python3 scripts/prepare_secrets.py' openssl verify -verify_hostname pi.hole -CAfile secrets/tls/pihole.crt etc-pihole/tls.crt
check 'Root filesystem over 90% full' python3 -c 'import shutil,sys; d=shutil.disk_usage("/"); sys.exit(d.free < d.total / 10)'
exit "$failed"
