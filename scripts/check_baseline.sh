#!/usr/bin/env bash
# Local 0B baseline. No credentials or application responses are printed.
set -uo pipefail
failed=0
check() {
  local label=$1
  shift
  if "$@" >/dev/null 2>&1; then
    printf 'PASS %s\n' "$label"
  else
    printf 'FAIL %s\n' "$label"
    failed=1
  fi
}

http() {
  local code
  code=$(curl --noproxy '*' -sSL --max-time 8 -o /dev/null -w '%{http_code}' "$1") && [[ $code == 200 ]]
}

dns() {
  dig "$@" +time=3 +tries=2 +short @127.0.0.1 example.org A | grep -Eq '^[0-9]+\.'
}

api() {
  timeout 12 docker exec "$1" python -I -c '
import json, sys, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/" + sys.argv[1], timeout=5) as r:
    sys.exit(json.load(r).get("status") != "ok")' "${2:-}"
}

check 'Host DNS' getent ahostsv4 example.org
check 'Pi-hole UDP' dns +notcp
check 'Pi-hole TCP' dns +tcp
check 'Pi-hole admin' http http://127.0.0.1:84/admin/
check 'HTTPS dashboard login and protected APIs' python3 scripts/check_ingress.py
check 'Plex identity' http http://127.0.0.1:32400/identity
for service in homelab-api-1 homelab-api-2 diagnostics_api; do
  check "$service" api "$service"
done
check 'API to Redis' api homelab-api-1 cache/
check 'Postgres readiness' timeout 10 docker exec -u postgres postgres_n8n pg_isready -d n8n
check 'n8n readiness' timeout 10 docker exec n8n node -e 'fetch("http://127.0.0.1:5678/healthz/readiness").then(r=>process.exit(r.status===200?0:1))'
exit "$failed"
