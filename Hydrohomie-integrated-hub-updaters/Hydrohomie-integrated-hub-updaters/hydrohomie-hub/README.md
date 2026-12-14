# HydroHomie Hub

A local flood-monitoring hub for a barangay. Sensor nodes measure river level and a float switch, send signed LoRa packets to a hub board, and a Django app on the hub PC shows the readings, raises alerts and sends SMS warnings to residents.

## How the data flows

1. Each sensor node (Heltec WiFi LoRa 32 V4) reads an ultrasonic sensor and a float switch.
2. The node sends one signed LoRa packet: `node,cm,float,seq,mac`.
3. The hub board (same board type) checks the MAC and the sequence number, then prints one JSON line over USB serial.
4. `serial_bridge` on the PC reads that line and saves the reading through the Django app.
5. The app decides whether to raise an alert, shows the dashboard, sends SMS (Twilio) and can publish a summary to the public website.

## Folder layout

| Path | What it holds |
|---|---|
| `hydrohomie/` | Django project settings and URLs |
| `monitor/` | The app: models, pages, API, roles, audit log, SMS, publisher |
| `desktop/` | Desktop window that runs the app on the hub PC |
| `firmware/hydrohomie_hub/` | Hub board sketch (receives and verifies packets) |
| `firmware/hydrohomie_node/` | Node sketch (reads sensors, sends signed packets) |
| `pwa/` | Resident phone app (served at `/app/`), see `docs/mobile-app.md` |
| `templates/` | HTML templates |
| `docs/` | Design notes, security controls, runbook |

## Set up for development

Windows: double-click `setup_hydrohomie.bat` once, then `start_hydrohomie.bat`. Step by step: `docs/setup.md`. Resident data protection: `docs/privacy-and-security.md`.

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\make_env.py
python manage.py migrate
python manage.py runserver
```

Use `pip install -r requirements-desktop.txt` as well on the hub PC. On first start, open `/setup/` to create the first administrator account.

TODO (fill in): how the hub PC starts the desktop app and the serial bridge.

## Configuration

Settings live in a `.env` file in the data folder, never in Git. Staff can edit the allowed ones on the Settings page. Secrets such as `LORA_SHARED_SECRET` and `PUBLIC_SITE_TOKEN` are never shown on screen. Set `HYDROHOMIE_HTTPS=1` to run the HTTPS profile.

## Resident phone app

Residents install a web app that shows the flood map, alerts and evacuation centers, and can call for help with their exact location. Staff handle requests on the **Help requests** page. Setup, security notes, identity verification and SMS opt-in are in `docs/mobile-app.md`.

## Roles

| Role | Access |
|---|---|
| Viewer | Monitoring dashboard only |
| Operator | Also thresholds, announcements, residents, SMS log, public site, nodes (view) |
| Admin | Also add and edit nodes, users, audit log, system status, settings |

An account with no role has no access. Admins manage accounts on the Users page.

## Firmware

```bat
python manage.py flash_node --sketch hydrohomie_hub --port COM5
python manage.py flash_node --sketch hydrohomie_node --node-id Z1 --port COM6
```

The command writes `secret.h` (and `node_id.h` for nodes) from `.env`, compiles with `arduino-cli` and uploads. Those generated headers are git-ignored. Add the node on the Nodes page first. Flash the hub and all nodes together after any change to the packet format or the secret.

## Tests and checks

```bat
python manage.py test
python -m bandit -r desktop hydrohomie monitor -ll
pip-audit -r requirements.txt -r requirements-desktop.txt
```

See `docs/security-controls.md` for what each control is and which test covers it, and `docs/runbook.md` for day-to-day tasks.
