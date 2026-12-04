#!/bin/sh
# Apply the media network settings before LinuxServer starts qBittorrent.
set -eu
conf=/config/qBittorrent/qBittorrent.conf
if [ ! -r "$conf" ] || [ ! -d /sys/class/net/tun0 ]; then
    echo 'Waiting for the existing qBittorrent profile and tun0.' >&2
    exit 1
fi

umask 077
tmp=$(mktemp "$conf.XXXXXX")
trap 'rm -f "$tmp"' EXIT
awk '
    function setting(section, key, value) {
        managed[section SUBSEP key] = 1
        additions[section] = additions[section] key "=" value "\n"
    }
    BEGIN {
        setting("BitTorrent", "Session\\Interface", "tun0")
        setting("BitTorrent", "Session\\InterfaceName", "tun0")
        setting("BitTorrent", "Session\\InterfaceAddress", "")
        setting("Network", "PortForwardingEnabled", "false")
        setting("WebUI", "UseUPnP", "false")
        setting("WebUI", "LocalHostAuth", "true")
        setting("WebUI", "AuthSubnetWhitelistEnabled", "false")
        setting("WebUI", "CSRFProtection", "true")
        setting("WebUI", "HostHeaderValidation", "true")
        setting("WebUI", "ServerDomains", "\"localhost;127.0.0.1;gluetun\"")
        setting("WebUI", "ReverseProxySupportEnabled", "false")
    }
    { sub(/\r$/, "") }
    /^\[.*\]$/ {
        section = substr($0, 2, length($0) - 2)
        if (section in seen) exit 1
        seen[section] = 1
        print
        printf "%s", additions[section]
        next
    }
    section == "WebUI" && /^Password_PBKDF2="?@ByteArray\([A-Za-z0-9+\/=]+:[A-Za-z0-9+\/=]+\)"?$/ { password = 1 }
    { key = substr($0, 1, index($0, "=") - 1) }
    !((section SUBSEP key) in managed) { print }
    END {
        if (!password) exit 1
        for (section in additions)
            if (!(section in seen)) printf "\n[%s]\n%s", section, additions[section]
    }
' "$conf" > "$tmp" || {
    echo 'A valid profile with a persistent Web UI password is required.' >&2
    exit 1
}
if ! cmp -s "$tmp" "$conf"; then
    chown "$PUID:$PGID" "$tmp"
    mv "$tmp" "$conf"
fi
rm -f "$tmp"
exec /init
