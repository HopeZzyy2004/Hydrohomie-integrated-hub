# Deploy HydroHomie on a cloud server (VPS)

## What you need
1. A small Linux server: Ubuntu 22.04 or 24.04, 1 GB RAM is enough (DigitalOcean, Vultr, Hetzner, AWS Lightsail ...). Note its public IP.
2. A domain name, for example `hydro.yourbarangay.org`. Add a DNS **A record** pointing to the server IP. HTTPS needs a domain.
3. Your iProg SMS API token (a new one, not one pasted in chat).

## Install (about 10 minutes)
1. Copy the project to the server. From your PC: `scp hydrohomie-hub-integrated.zip root@SERVER_IP:/root/`
2. Log in: `ssh root@SERVER_IP`
3. Run:
```
apt-get install -y unzip
unzip hydrohomie-hub-integrated.zip
cd hydrohomie-hub
sudo bash deploy/install.sh hydro.yourbarangay.org
```
It installs everything, creates `.env` with new random keys, turns on HTTPS-only mode, sets daily backups, opens only ports 22, 80 and 443, and asks you to create the admin login.
4. Edit `/opt/hydrohomie/hydrohomie-hub/.env`: set `IPROG_API_TOKEN=...` and `SMS_ENABLED=True`, then `systemctl restart hydrohomie`.
5. **Copy `.env` off the server** (password manager or USB). It holds `FIELD_ENCRYPTION_KEY`. Keep it apart from the backups in `/opt/hydrohomie/backups`.
6. Open `https://hydro.yourbarangay.org/` (staff) and `https://hydro.yourbarangay.org/app/` (residents).

## Check it
`cd /opt/hydrohomie/hydrohomie-hub && sudo -u hydrohomie DJANGO_SETTINGS_MODULE=hydrohomie.settings /opt/hydrohomie/venv/bin/python manage.py check_ready`
Logs: `journalctl -u hydrohomie -f`  Restart: `systemctl restart hydrohomie`

## Updating later
Upload the new zip, unzip, `sudo bash deploy/install.sh your.domain`. It keeps your `.env` and database and keeps the old folder as `hydrohomie-hub.old.<time>`.

## Security notes
- Staff pages are public on the internet by default, protected by login lockout and roles. To limit them to your team's IPs, uncomment the block in `/etc/caddy/Caddyfile` and `systemctl reload caddy`.
- Use strong admin passwords. Only the Admin role can erase residents or reset passwords.
- Turn on your provider's automatic server snapshots as well.

## Sensors and the cloud server (important)
The LoRa hub board plugs into a computer by USB, and the serial bridge writes readings straight into the hub's database. A cloud server has no USB board, so for real sensors you also need a small computer at the barangay (any old PC or a Raspberry Pi) that reads the board and sends readings to the server over the internet. That sender (a secure gateway endpoint plus a forwarder program) is **not built yet**. Until then, the cloud hub works for the resident app, accounts, SOS, announcements, SMS and `simulate_readings` demos.
