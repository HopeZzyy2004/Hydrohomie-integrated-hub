# Cloud owner guide

Only the cloud owners (two people) do these steps. Everyone else uses the hub as a normal staff user.

## Enroll a new hub computer

1. Sign in at `/admin/` with an owner (superuser) account.
2. Open **Enrollment codes** and press **Add**. Tick "grants staff admin" only for a computer that must create staff accounts.
3. Save. The code appears once at the top of the page. It works for one computer and expires after 15 minutes.
4. Enter the code on the new computer's first-run screen (added in a later package).

Without the admin site you can run `python manage.py create_enrollment_code --note "Barangay hall laptop"` on Railway.

## Remove a lost or stolen computer

Open **Device tokens**, tick the computer, choose **Revoke selected devices**. Its token stops working immediately.

## Railway settings

| Variable | Value | Purpose |
|---|---|---|
| `TRUSTED_PROXY_COUNT` | `1` | Railway is one proxy in front of the app. Needed so rate limits use the real visitor address |
| `DEVICE_RATE_LIMIT_PER_MINUTE` | `600` (default) | Requests per minute allowed for one computer |

After deploying, run `python manage.py migrate` (your existing deploy step already does this if it runs migrations).

## Check once after deploying

Open `/admin/` and sign in with a wrong password six times. The sixth try must show "Too many sign-in attempts". If it never does, the proxy setting is wrong.

## Routine

- Run `python manage.py prune_security_data` monthly. It removes old counters, expired codes and audit entries older than a year.
- The **Audit log** page is read-only and lists enrollments, revocations and failed or blocked sign-ins.
