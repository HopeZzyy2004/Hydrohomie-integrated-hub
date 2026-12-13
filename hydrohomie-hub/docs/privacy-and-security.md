# Protecting resident information

| Data | How it is protected |
|---|---|
| Passwords | Never stored. Only a salted PBKDF2 hash. Not even an admin can read one. Weak or common passwords are refused (8+ characters, not all digits). Admins can only set a new one. |
| Names, phone numbers, addresses, emergency contact, SOS location and notes, SMS log numbers | Encrypted in the database (Fernet: AES-128 + integrity check) using `FIELD_ENCRYPTION_KEY`. A stolen database file or backup shows only scrambled text. |
| One account per phone number | Enforced with a keyed hash of the number (`phone_hash`), so duplicates are blocked without storing a searchable plain number. |
| Phone login tokens | Random, stored only as hashes, expire after 90 days unused, max 5 phones per account, revoked on sign-out or deactivation. |
| Login attempts | Rate limited (app and admin). Admin login locks after repeated failures (django-axes). |
| Who sees it | Admin and Operator see residents and SOS. Viewer cannot. Residents see only their own data. Erase and password reset are Admin only. All changes are in the audit log. |
| Browsers | Resident pages and API answers are sent `no-store`, so they are not kept in browser caches. |
| Logs | Phone numbers are masked (`+63917***4567`) in logs and error messages. |
| Transport | Use HTTPS (cloudflared or Caddy). Never expose plain HTTP beyond your own LAN. |

## Keys: the one thing you must not lose
`FIELD_ENCRYPTION_KEY` lives in `.env`. Back it up separately from the database. If the key is lost or changed, resident data shows as `[cannot decrypt]` and cannot be recovered.
Rotating: put the old key in `FIELD_ENCRYPTION_OLD_KEYS`, set a new `FIELD_ENCRYPTION_KEY`, run `python manage.py rotate_encryption_key`, then remove the old key. Rotate `SECRET_KEY` (sessions) and the Semaphore/Twilio keys if they were ever pasted in chat, email or screenshots.

## Erasing a resident
Admin > App accounts > **Erase**, or delete them on the Residents page. This removes the account, tokens and resident record and blanks their name, number, address and location in past help requests and SMS logs.

## Limits you should know
- Keys on the same PC as the database protect against a copied database or backup, not against someone with full control of the running hub PC. Use a Windows login password, disk encryption (BitLocker) and keep the PC physically secure.
- SMS text itself travels through the SMS provider and the phone network.
- The Philippines Data Privacy Act applies. Show residents what you collect and why (a short consent notice at sign-up), name a person responsible for the data, and keep data only as long as needed (`purge_old_data`).
