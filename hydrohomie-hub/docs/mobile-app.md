# Resident phone app

A web app (PWA) that residents install on their phones. It is served by the hub at `/app/` and talks to the hub at `/api/app/`. It shows the water-level map, flood alerts, evacuation centers and a call-for-help (SOS) button.

## What connects to what

| Resident app | Hub (Django) | Where staff see or control it |
|---|---|---|
| Sensor zones on the map (level, normal / rising / danger) | `SensorNode`, `SensorReading`, `Alert` | Monitoring, Nodes, Thresholds |
| Flood alert and "all clear" notifications | A new `Alert` and its resolution | Raised by the existing sensor rules |
| Announcements and warnings | `Announcement` with **Alert level in the app** | Announcements page |
| Evacuation center list and places left | `EvacuationCenter` | **Evac centers** page |
| Sign-up and sign-in | `AppAccount` linked to a `Resident` | Residents page (they also get SMS warnings) |
| Call for help with exact location | `SosRequest` | **Help requests** page |

Alert rules are unchanged: an alert still needs the ultrasonic distance and the float switch to agree. The app shows **danger** while an alert is active, **rising** when only one sensor is high, and **normal** otherwise. A zone is marked "Sensor offline" if nothing was heard for 2 minutes.

## Set up (once)

1. `python manage.py migrate`
2. **Nodes** page (Admin): for each zone enter *latitude* and *longitude*. Zones without coordinates are not shown in the app.
   - Optional *road path*: the flood-prone road, one `latitude, longitude` point per line (at least 2). It is drawn red on the map when the zone floods.
   - On the public-site zone page set *sensor height (cm)*. The app shows water level (m) = height minus measured distance. Without it the app shows "—" for the level and still shows the status.
3. **Evac centers** page: add each center with its position, capacity and contact number.
4. Open `https://<hub address>/app/` on a phone, then *Add to Home screen*.

## Resident accounts

Residents create their own account in the app (name, username, Philippine mobile number, password). Rules:

- **One account per phone number.** `0917 123 4567`, `09171234567` and `+63 917 123 4567` are the same number. A second sign-up with it is refused (also enforced in the database).
- **Role: Resident.** A resident account works only in the phone app. It cannot sign in to this dashboard or use the staff API (tested).
- **Monitored.** Open **App accounts**: name, username, phone, status, when they joined, when they were last active, how many help requests they sent. Operators can **Block** (signs the phone out and stops sign-in), **Unblock**, or **Sign out** all of a resident's phones. Admins can set a **New password** for someone who forgot theirs. All of these go in the Audit log.
- Each resident is also added to **Residents**, so they receive SMS warnings. Untick *Receives SMS* there to opt a resident out.

## Alerts by app and by SMS

| What happens | In the app | By SMS |
|---|---|---|
| Sensor alert (distance low **and** float on) | Flood alert and later "All clear" | Text to residents who opted in (your existing rule, with cooldown) |
| Announcement with **Also send as SMS to residents** ticked | Shown with its alert level | Text to every opted-in resident, once |
| Announcement without the tick | Shown | Not sent |

Residents who signed up in the app have no zone set, so they receive alerts from every zone. Set a zone on the Residents page to limit it.

SMS works with **iProg SMS** (sms.iprogtech.com), **Semaphore** (semaphore.co) or **Twilio**. Choose one in `.env` with `SMS_PROVIDER`; see `.env.example`.

**iProg SMS**
Put these in `.env`:
```
SMS_ENABLED=True
SMS_PROVIDER=iprog
IPROG_API_TOKEN=your-token
```
Then test with `python manage.py send_test_sms +639XXXXXXXXX`. If iProg refuses it, the reason appears on the SMS log page.

**Semaphore**
1. Register at semaphore.co and verify your account.
2. Buy some credits. Each credit is one 160-character text.
3. Copy your **API key** from your account page.
4. Put this in `.env`:
   ```
   SMS_ENABLED=True
   SMS_PROVIDER=semaphore
   SEMAPHORE_API_KEY=your-key
   ```
   If Semaphore reports that you have no sender name, register one on your Semaphore account page and add `SEMAPHORE_SENDER_NAME=YourName`.
5. Test: `python manage.py send_test_sms +639XXXXXXXXX`. It should print `Status: SENT`.

`SEMAPHORE_PRIORITY=True` skips Semaphore's queue for faster delivery (2 credits per message). Consider it for flood alerts.

**Twilio:** `SMS_PROVIDER=twilio` plus `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM` (or `TWILIO_MESSAGING_SERVICE_SID`).

`SENT` means the provider accepted the message, not that the phone received it. Test with a few real numbers on different networks (Globe, Smart, DITO) before relying on it in a flood. Every message is listed in **SMS Log**. Messages are limited to 320 characters here, with no links or phone numbers. Semaphore ignores any text that starts with the word "TEST", so the hub adds a prefix when needed.

Declaring a disaster by hand (no sensors needed): Announcements, New announcement, level **Danger**, tick **Also send as SMS to residents**.

## Starting it on Windows

Double-click `start_hydrohomie.bat` (leave it open), then `start_phone_link.bat` (leave it open too) to get the phone address. Open that address plus `/app/` on the phone.

## Running it before the sensors are ready

The simulator sends readings through the same code the serial bridge uses, so alerts, SMS and the app behave as they will with real hardware.

```bat
python manage.py simulate_readings --node Z1 --distance 250
python manage.py simulate_readings --node Z1 --distance 80 --float
python manage.py simulate_readings --node Z1 --flood --interval 3
```

A reading with distance at or below the node's threshold **and** the float on raises an alert (your existing rule). `--flood` makes the water rise, hold, then fall, so you can watch normal, rising, danger and all clear on the phone. Add the node and its threshold first, and give it a latitude and longitude. Nodes still show "Sensor offline" if no reading arrived in the last 2 minutes.

When the hardware is ready, start `serial_bridge` as usual. Nothing else changes.

## How the dispatcher uses it

Open **Help requests**. Press **Sound off** once to switch the alarm on (browsers need one click). A new request rings until someone presses *Acknowledge*. Each card shows the exact coordinates, accuracy, how long ago the location was updated (it follows the phone), the resident's phone and emergency contact, and buttons for Google Maps and OpenStreetMap.

Status buttons: **Acknowledge** → **Dispatch rescuers** → **Rescuers arrived** → **Resolve**. Each change reaches the phone within about 3 seconds. When rescuers arrive, the phone sounds an alarm until the resident taps "I've been found". Every status change is written to the Audit log.

## Letting phones reach the hub

The hub normally listens on the barangay PC only. Phones need an HTTPS address, because GPS and "install" only work on HTTPS.

- **On the same Wi-Fi:** the existing `CaddyFile` already serves `https://<LAN address>:8443`. The phone must trust that certificate.
- **From anywhere:** use a tunnel or a small public server in front of the hub. Use `docs/CaddyFile.public.example`, which forwards **only** `/app/*` and `/api/app/*`. The dashboard, `/admin/` and the staff API stay on the private address.

Set in `.env`: `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to include the public host name.

## Security notes

- Residents have their own accounts, separate from staff users. A resident token is useless on the staff API and dashboard (tested).
- Tokens are random, stored as a hash, one per phone (5 phones per account), and revoked on sign-out or when an admin untick *is active* on the account.
- Sign-in is limited to 10 failures per username and 60 per connection every 15 minutes; sign-up and SOS are rate limited.
- The app page needs a looser browser policy than the dashboard (map library from unpkg.com, OpenStreetMap tiles, GPS). That policy applies **only** to `/app/`.
- SOS data includes names, phone numbers and live locations. Only Operator and Admin roles can open Help requests. Viewers cannot.

## Limits to know about

- The app checks for news every 3 seconds while it is open. It cannot wake a phone that is closed or asleep. Keep SMS warnings for that, and tell residents to keep the app open during floods.
- The map needs internet on the phone (OpenStreetMap). Without it the app shows a simplified map.
- Polling is light, but the hub PC serves every open phone. Test with the number of phones you expect.
- Accounts get no email or SMS verification. A resident who signs up with a phone number already on the Residents list is linked to that record.
- Not covered: password reset (an admin can untick *is active* and have the resident register again with a new username), push notifications, SMS to the emergency contact.

## Tests

`python manage.py test monitor.test_app_api` covers sign-up, sign-in limits, the SOS flow with dispatcher updates reaching the phone, alerts, announcements, evacuation centers, role checks and the headers on `/app/`.
