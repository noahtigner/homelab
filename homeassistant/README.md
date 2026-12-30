# Home Assistant on homelab-mini

Reserve 192.168.1.100 for enp1s0. Home Assistant uses host networking and listens on all interfaces by default. Manage HTTP under Settings → System → Network. With UFW active and default incoming traffic denied, allow the local subnet:

```sh
sudo ufw allow in on enp1s0 from 192.168.1.0/24 to 192.168.1.100 port 8123 proto tcp comment 'Home Assistant LAN'
```

From the repository root run `docker compose -f compose.home.yml up -d`. Visit http://192.168.1.100:8123 from a LAN device to claim the owner account, enable MFA in your profile and install the Companion App.

Use Settings → Devices & services → Add integration:

- **VeSync**: sign in with the account used to register the Levoit purifiers. This integration requires cloud access. Check each model for supported controls.
- **Airthings BLE**: unblock Bluetooth with `sudo rfkill unblock bluetooth`. Check `bluetoothctl show` and run `bluetoothctl power on` only if needed. Install the container AppArmor profile and start with Bluetooth access:

  ```sh
  sudo install -m 0644 homeassistant/homelab-ha /etc/apparmor.d/homelab-ha
  sudo apparmor_parser -r /etc/apparmor.d/homelab-ha
  docker compose -f compose.home.yml -f compose.home.bluetooth.yml up -d
  ```

  Keep both files in subsequent Compose commands. This grants host networking capabilities and system bus access for Bluetooth. Confirm Bluetooth discovery and check sensor readings within range.
- **Matter**: NetworkManager profile `homelab-mini` uses `ipv6.method link-local` on enp1s0 for Wi-Fi Matter devices. Connect the Matter integration to `ws://127.0.0.1:5580/ws`. For a Nest already in Google Home, generate a fresh sharing code under Linked Matter apps & services and enter it in the Companion App. Back up `homelab-home_matter_data` separately with Matter Server stopped; it holds controller credentials. Thread devices require a border router and routable local IPv6.

The Indoor Environment sidebar dashboard is defined in `indoor.yaml`. The production React dashboard displays readings from `export.yaml`, which publishes a snapshot at startup and every minute. Start the home stack before the production dashboard on a new host to create `homelab_indoor_snapshot`. Caddy mounts this volume read-only and serves `/indoor.json` behind dashboard authentication. Guest mode hides the cards only. If you rename entities, update both YAML files and recreate Home Assistant with the Bluetooth overlay.

Runtime data lives in `homelab-home_home_config`. Never use `down -v` for routine maintenance. The main YAML is a read-only bind mount; edit it in this repository. Keep secrets out of it. Configure automatic backups in Settings → System → Backups, save the recovery key separately and download a copy off-host. Before changing the image pin, back up and record the current revision. Run `docker compose -f compose.home.yml up -d` after updating. Check `docker compose -f compose.home.yml logs --tail 50 homeassistant` and verify device states. For recovery use the matching revision and restore the backup during fresh onboarding.
