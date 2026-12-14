# Resident phone app

A web app (PWA) that residents install on their phones. It is served by the hub at `/app/` and talks to the hub at `/api/app/`. It shows the water-level map, flood alerts, evacuation centers and a call-for-help (SOS) button.

## What connects to what

| Resident app | Hub (Django) | Where staff see or control it |
|---|---|---|
| Sensor zones on the map (level, normal / rising / danger) | `SensorNode`, `SensorReading`, `Alert` | Monitoring, Nodes, Thresholds |
| Flood alert and "all clear" notifications | A new `Alert` and its resolution | Raised by the existing sensor rules |
| Announcements and warnings | `Announcement` with **Alert level in the app** | Announcements page |
| Evacuation center list and places left | `EvacuationCenter` | **Evac centers** page |
| Sign-up and sign-in | `AppAccount` linked to a `Resident` | **Resident app accounts** page |
| Call for help with exact location | `SosRequest` | **Help requests** page |

Alert rules are unchanged: an alert still needs the ultrasonic distance and the float switch to agree. The app shows **danger** while an alert is active, **rising** when only one sensor is high, and **normal** otherwise. A zone is marked "Sensor offline" if nothing was heard for 2 minutes.

## Set up (once)

1. `python manage.py migrate`
2. **Nodes** page (Admin): for each zone enter *latitude* and *longitude*. Zones without coordinates are not shown in the app.
   - Optional *road path*: the flood-prone road, one `latitude, longitude` point per line (at least 2). It is drawn red on the map when the zone floods.
   - On the public-site zone page set *sensor height (cm)*. The app shows water level (m) = height minus measured distance. Without it the app shows "—" for the level and still shows the status.
3. **Evac centers** page: add each center with its position, capacity and contact number.
4. Open `https://<hub address>/app/` on a phone, then *Add to Home screen* (Android Chrome: menu ⋮ → **Install app**). The Android WebView wrapper project is in `android-app/`; it loads the hosted PWA and does not bundle these server-side changes.

The phone app connects to the **hub** at `/api/app/`. Do not point it at the public website: the public site accepts hub-to-site snapshots at `/api/ingest/`, not resident sign-ins or help requests. The hub publishes sensor zones and announcements to the public site using its server-side `PUBLIC_SITE_TOKEN`; never place that token in the phone app, a PWA, or an APK. Configure the hub's public-site ingest token in the hub's private `.env`, enable `PUBLIC_PUBLISH_ENABLED`, and keep the hub's publisher service running. The app's data reaches the public PostgreSQL database through the hub publisher; the phone never connects directly to PostgreSQL.

For a hub hosted at a different address, set **Profile → Monitoring server address** to its HTTPS origin (for example `https://hub.example.org`) and tap **Connect**. The hub must be reachable by phones and serve `/app/` and `/api/app/` over HTTPS. The public-site URL alone is not a substitute for a hub address.

When an already signed-in resident loses the connection, a new SOS request is retained in that phone's browser storage and retried when the hub is reachable again. The screen says **NOT SENT** until the hub confirms receipt. The pending location stays on that phone until it is sent or the resident deletes the unsent request; signing out does not delete it, and only the same account can retry it. This does not provide background delivery while the app/browser is closed, and first-time sign-up or sign-in still needs a connection. Residents must call emergency services directly for urgent help; an offline queued request is not received by dispatchers until it syncs.

## Resident accounts

Residents create their own account in the app (name, username, Philippine mobile number, password). Rules:

- **Existing Residents records cannot be claimed by public sign-up.** If the phone is already on the Residents list, staff must use **Resident app accounts → Create account** after checking identity through trusted records. Public sign-up with that number is rejected without returning the resident's details.
- **Unverified accounts cannot send SOS.** New public sign-ups are unverified. Operators may verify an account after checking identity in person or against trusted records. The account list has an explicit verify/revoke action and records changes in the Audit log.
- **One account per phone number.** `0917 123 4567`, `09171234567` and `+63 917 123 4567` are the same number. A second sign-up with it is refused (also enforced in the database).
- **Role: Resident.** A resident account works only in the phone app. It cannot sign in to this dashboard or use the staff API (tested).
- **Monitored.** Open **App accounts**: name, username, phone, status, when they joined, when they were last active, how many help requests they sent. Operators can **Block** (signs the phone out and stops sign-in), **Unblock**, or **Sign out** all of a resident's phones. Admins can set a **New password** for someone who forgot theirs. All of these go in the Audit log.
- New self-sign-ups have SMS alerts **off** by default. Operators should enable *Receives SMS* on the Residents page only after the resident agrees. Set each resident's zone to limit SMS alerts; a resident without a zone may receive SMS alerts from all zones. The app's live flood alert feed is system-wide.
- Staff-created accounts use a resident already in the Residents list. Give login details to the resident privately.

On the **Call for help** page, residents first choose **Trapped**, **Need evacuation**, **Medical help**, or **Other**. The SOS controls appear only after a choice; **Other** also requires a short description. The server independently checks both the category and account verification. Urgent emergencies should still be called in directly to 911.

Residents can open **Profile → Message the admin** to send a text inquiry and read staff replies. Messages require a live connection, are not queued offline, and are encrypted in the hub database. Operators reply from the dashboard's **Resident messages** inbox.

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
- **From anywhere:** run `start_phone_link.bat`. It requires Caddy and `cloudflared`; it puts a restricted Caddy proxy in front of the hub and exposes **only** `/app/*` and `/api/app/*`. Keep both windows open. Do not tunnel directly to port 8000; that would expose staff routes as well. For a permanent domain, use `docs/CaddyFile.public.example`, which applies the same path restriction.

For a permanent domain, set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in `.env` to include its hostname. The temporary phone-link proxy rewrites the upstream host to `127.0.0.1`, which is already allowed by the local development settings.

## Security notes

- Residents have their own accounts, separate from staff users. A resident token is useless on the staff API and dashboard (tested).
- Tokens are random, stored as a hash, one per phone (5 phones per account), and expire after 30 days or 90 days of inactivity. They are revoked on sign-out or when staff block the account.
- Sign-in is limited to 10 failures per username and 60 per client IP every 15 minutes; sign-up and SOS are rate limited. Client IP forwarding headers are used only when the immediate proxy is listed in `TRUSTED_PROXY_IPS`; configure this to match the actual reverse proxy.
- The app page needs a looser browser policy than the dashboard (OpenStreetMap tiles and GPS). Leaflet is self-hosted and cached with the PWA shell. OSM tiles still need internet; if tiles fail the app switches to its built-in schematic map. That policy applies **only** to `/app/`.
- SOS data includes names, phone numbers and live locations. Only Operator and Admin roles can open Help requests. Viewers cannot.

## Limits to know about

- The app checks for news every 3 seconds while it is open. It cannot wake a phone that is closed or asleep. Keep SMS warnings for that, and tell residents to keep the app open during floods.
- The map needs internet on the phone (OpenStreetMap). Without it the app shows a simplified map.
- Polling is light, but the hub PC serves every open phone. Test with the number of phones you expect.
- No email or SMS identity verification is performed. Staff verification is required before SOS, but it is a manual identity check, not phone-number verification.
- Not covered: password reset (an admin can untick *is active* and have the resident register again with a new username), push notifications, SMS to the emergency contact.

## Tests

`python manage.py test monitor.test_app_api` covers sign-up, sign-in limits, the SOS flow with dispatcher updates reaching the phone, alerts, announcements, evacuation centers, role checks and the headers on `/app/`.
