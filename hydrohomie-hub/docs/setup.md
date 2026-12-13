# HydroHomie setup (Windows hub PC)

## First time
1. Install Python 3.12 or newer from python.org. Tick **Add Python to PATH**.
2. Double-click `setup_hydrohomie.bat`. It makes the `.venv`, installs everything, creates `.env` with random keys, sets up the database and asks you to create the administrator login.
3. **Back up `.env` now** (USB stick or password manager). It holds `FIELD_ENCRYPTION_KEY`. Without it the residents' names, phone numbers and addresses cannot be read again, even by you.
4. Open `.env` in Notepad and set:
   - `IPROG_API_TOKEN=` your token from your iProg SMS account, `SMS_PROVIDER=iprog`, and `SMS_ENABLED=True`
   - `ALLOWED_HOSTS=` add your own domain if you have one (the `.trycloudflare.com` default is for testing)
5. Double-click `start_hydrohomie.bat` and leave the window open.
   - Admin: http://127.0.0.1:8000/  Residents' app: http://127.0.0.1:8000/app/
6. Check everything: `python manage.py check_ready` (shows OK or what to fix) and `python manage.py send_test_sms +639XXXXXXXXX`.

## Letting residents' phones reach the hub
Double-click `start_phone_link.bat` for a temporary public link (testing), or see `docs/mobile-app.md` and `docs/CaddyFile.public.example` for a permanent HTTPS address. Residents open the link, tap **Sign up**, then "Add to Home screen".

## What residents get
- They create their own account in the app (name, phone, address, password). One account per phone number.
- The account appears in the admin under **App accounts** and **Residents** with the role *resident*. Residents can only use the app. They cannot open the admin.
- During a flood they get the alert on the app and by SMS.

## Connecting the sensors (when the boards are ready)
1. Put the same `LORA_SHARED_SECRET` in `.env` (already generated). Flash boards with `python manage.py flash_node --sketch hydrohomie_hub --port COM5` then `--sketch hydrohomie_node --node-id Z1`.
2. Plug the hub board into the PC by USB. Start the serial bridge (see `docs/runbook.md`).
3. In the admin, add each sensor node (same ID, e.g. Z1) with its map position and alert levels.
4. Until the hardware exists, `python manage.py simulate_readings` feeds fake readings so you can demo the whole flow.
5. Confirm: dashboard shows the live level, an alert sends SMS and an app notification.

## Updating an existing install
Extract the new files over the old folder, then run in the project folder (venv active):
```
pip install -r requirements.txt
python manage.py migrate
python manage.py check_ready
```
The first start creates `FIELD_ENCRYPTION_KEY` in `.env` if it is missing, and the migration encrypts the resident data already stored. **Back up `.env` and `db.sqlite3` before updating.**

## Routine
- Monthly: `python manage.py purge_old_data` (deletes old finished help requests and SMS logs).
- Back up with `python manage.py backup_data`. Keep the backup and `.env` in different places.
