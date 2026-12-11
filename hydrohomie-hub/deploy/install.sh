#!/usr/bin/env bash
# One-time install on a fresh Ubuntu 22.04/24.04 server. Run as root from the project folder:
#   sudo bash deploy/install.sh hydro.example.org
set -euo pipefail
DOMAIN="${1:?Usage: sudo bash deploy/install.sh your.domain.org}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/hydrohomie

apt-get update
apt-get install -y python3-venv python3-pip caddy ufw
id hydrohomie >/dev/null 2>&1 || useradd --system --home $APP --shell /usr/sbin/nologin hydrohomie
mkdir -p $APP/backups
rm -rf $APP/hydrohomie-hub.new && cp -r "$SRC" $APP/hydrohomie-hub.new
if [ -d $APP/hydrohomie-hub ]; then   # update: keep .env and the database
  cp -n $APP/hydrohomie-hub/.env $APP/hydrohomie-hub.new/.env 2>/dev/null || true
  cp -n $APP/hydrohomie-hub/db.sqlite3 $APP/hydrohomie-hub.new/db.sqlite3 2>/dev/null || true
  mv $APP/hydrohomie-hub $APP/hydrohomie-hub.old.$(date +%s)
fi
mv $APP/hydrohomie-hub.new $APP/hydrohomie-hub
cd $APP/hydrohomie-hub

[ -d $APP/venv ] || python3 -m venv $APP/venv
$APP/venv/bin/pip install -q --upgrade pip
$APP/venv/bin/pip install -q -r requirements.txt

$APP/venv/bin/python scripts/make_env.py
python3 - "$DOMAIN" <<'PY'
import sys, re
from pathlib import Path
d = sys.argv[1]
p = Path(".env"); lines = [l for l in p.read_text().splitlines()
    if not re.match(r"(ALLOWED_HOSTS|CSRF_TRUSTED_ORIGINS|HYDROHOMIE_HTTPS|DEBUG)=", l)]
lines += [f"ALLOWED_HOSTS={d}", f"CSRF_TRUSTED_ORIGINS=https://{d}", "HYDROHOMIE_HTTPS=1", "DEBUG=False"]
p.write_text("\n".join(lines) + "\n")
PY
chown -R hydrohomie:hydrohomie $APP
chmod 600 .env
export DJANGO_SETTINGS_MODULE=hydrohomie.settings
sudo -u hydrohomie -E $APP/venv/bin/python manage.py migrate --noinput
sudo -u hydrohomie -E $APP/venv/bin/python manage.py collectstatic --noinput

cp deploy/hydrohomie.service /etc/systemd/system/hydrohomie.service
sed "s/hydro.example.org/$DOMAIN/" deploy/Caddyfile > /etc/caddy/Caddyfile
cat > /etc/cron.d/hydrohomie <<CRON
# Daily backup 02:30, monthly cleanup of old records
30 2 * * * hydrohomie cd $APP/hydrohomie-hub && DJANGO_SETTINGS_MODULE=hydrohomie.settings $APP/venv/bin/python manage.py backup_data
0 3 1 * * hydrohomie cd $APP/hydrohomie-hub && DJANGO_SETTINGS_MODULE=hydrohomie.settings $APP/venv/bin/python manage.py purge_old_data
CRON

ufw allow OpenSSH; ufw allow 80/tcp; ufw allow 443/tcp; ufw --force enable
systemctl daemon-reload
systemctl enable --now hydrohomie
systemctl restart caddy

echo
echo "Create the administrator login now:"
sudo -u hydrohomie -E $APP/venv/bin/python manage.py createsuperuser
echo
echo "Done. Open https://$DOMAIN/  (residents: https://$DOMAIN/app/)"
echo "NEXT: edit $APP/hydrohomie-hub/.env to add the iProg SMS token, set SMS_ENABLED=True, then: systemctl restart hydrohomie"
echo "AND copy $APP/hydrohomie-hub/.env to a safe place off this server. It holds the encryption key."
