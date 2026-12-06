# Security controls

| Control | How it works | Evidence |
|---|---|---|
| Sign-in lockout | django-axes locks an account after repeated failed sign-ins | `monitor/test_security.py` (lockout test) |
| Roles (deny by default) | Viewer, Operator and Admin; accounts with no role get a 403 | `monitor/test_roles.py` |
| User management | Admins create accounts and set roles; nobody can lower or deactivate their own account; superusers are not editable on screen | `monitor/test_users.py` |
| API permissions | Viewers may read; writing needs Operator or Admin | `monitor/test_users.py` (`ApiPermissionTests`) |
| Audit log | Successful saves are recorded with user, page name and record number; form contents are never stored | `monitor/test_audit.py` |
| Secrets out of source | The LoRa secret lives in `.env`; `secret.h` is generated and git-ignored | `monitor/test_firmware.py` (header generation and validation) |
| Flasher input checks | Node ID, port and sketch name are validated before reaching `arduino-cli` | `monitor/test_firmware.py` |
| Control Center settings | Only an allowlist of variables can be edited; secrets are never displayed | `monitor/test_control_settings.py` |
| Radio packet signing | HMAC-SHA256 over the packet, 8 bytes kept, compared in constant time | Hardware test (see below) |
| Replay protection | The hub accepts a packet only if its sequence number is higher than the last from that node; the node stores its counter ahead of use so reboots never reuse numbers | Hardware test (see below) |
| Backups | `backup_data` makes a consistent SQLite copy and keeps the newest 14 | `monitor/test_backup.py` |
| Resident app accounts | Separate from staff users; hashed tokens; a resident token cannot use the staff API or dashboard | `monitor/test_app_api.py` (`AccountTests`) |
| One account per phone number | Numbers are normalised; database uniqueness on resident and account | `monitor/test_resident_accounts.py` (`OneAccountPerPhoneTests`) |
| Resident accounts are monitored | Block, sign out and password reset are audited; password reset is Admin only | `monitor/test_resident_accounts.py` (`AccountMonitoringTests`) |
| Mass SMS is explicit and once only | Announcement SMS needs a tick, is sent once, and is length-checked | `monitor/test_resident_accounts.py` (`AnnouncementSmsTests`) |
| Resident app rate limits | Sign-in, sign-up and SOS are throttled | `monitor/test_app_api.py` |
| Personal data encrypted at rest | Names, phones, addresses, SOS location/notes, SMS log numbers use Fernet field encryption | `monitor/test_privacy.py` |
| One account per phone | Keyed blind index `phone_hash`, unique | `monitor/test_privacy.py`, `test_resident_accounts.py` |
| Key rotation and readiness check | `rotate_encryption_key`, `check_ready` | `monitor/test_privacy.py` |
| Erasure and retention | Admin-only erase scrubs SOS and SMS logs; `purge_old_data` | `monitor/test_privacy.py` |
| No browser caching of resident data | `no-store` on dashboard and API | `monitor/test_privacy.py` |
| Help requests are staff-only | Operator or Admin role; every status change is audited | `monitor/test_app_api.py` (`StaffAccessTests`, `SosFlowTests`) |

## Hardware test record

Tested by the owner at a separate site on 2026-12-02. No logs or screenshots were captured, so
these rows are the owner's report, not recorded evidence. Repeat the tests and attach serial output
when the hardware is next on the bench.

| Check | Expected | Date | Result |
|---|---|---|---|
| Hub and node flashed, readings reach the dashboard | `seq` rises about every 10 seconds | 2026-12-02 | Reported working (not recorded) |
| Node unplugged and replugged | Numbers continue upward, no `replay` message | 2026-12-02 | Reported working (not recorded) |
| Node flashed with a wrong secret | Hub prints `# rejected: bad mac` | 2026-12-02 | Reported working (not recorded) |
| Restore from a backup | Residents and audit log are present | | Pending |

## Known limitations (confirm and update)

- `axes.W006` is accepted. Lockout is keyed on username only, because the app listens on
  127.0.0.1 and every client has the same address. Reviewed 2026-12-02. Revisit if the app
  is ever exposed to a network.- `axes.W006` is accepted. Lockout is keyed on username only, because the app listens on
  127.0.0.1 and every client has the same address. Reviewed 2026-12-02. Revisit if the app
  is ever exposed to a network.