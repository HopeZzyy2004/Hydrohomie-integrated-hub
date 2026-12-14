"""Creates the .env file for a new HydroHomie hub: random secret keys, safe defaults.

Run from the project folder:  python scripts/make_env.py
It never overwrites an existing .env (it only adds keys that are missing).
"""
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

ENV = Path(__file__).resolve().parent.parent / ".env"

DEFAULTS = [
    ("SECRET_KEY", lambda: secrets.token_urlsafe(60), "Signs sessions. Never share it."),
    ("FIELD_ENCRYPTION_KEY", lambda: Fernet.generate_key().decode(),
     "Encrypts names, phone numbers and addresses. BACK THIS UP. Lose it and resident data is gone for good."),
    ("ALLOWED_HOSTS", lambda: "127.0.0.1,localhost,.trycloudflare.com", "Addresses the hub answers to."),
    ("CSRF_TRUSTED_ORIGINS", lambda: "https://*.trycloudflare.com", "Lets staff log in through the temporary phone link."),
    ("SMS_ENABLED", lambda: "False", "Change to True after you put your SMS key below."),
    ("SMS_PROVIDER", lambda: "iprog", "iprog, semaphore or twilio"),
    ("IPROG_API_TOKEN", lambda: "", "From your iProg SMS account (API token)."),
    ("SEMAPHORE_API_KEY", lambda: "", "From semaphore.co > API."),
    ("SEMAPHORE_SENDER_NAME", lambda: "", "Leave empty unless Semaphore approved a sender name."),
    ("LORA_SHARED_SECRET", lambda: secrets.token_hex(32), "Same value goes into the sensor and hub firmware."),
]


def main():
    existing = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
    have = {line.split("=", 1)[0].strip() for line in existing.splitlines() if "=" in line and not line.startswith("#")}
    added = []
    lines = [existing.rstrip("\n")] if existing.strip() else []
    for key, make, note in DEFAULTS:
        if key in have:
            continue
        lines.append(f"# {note}\n{key}={make()}")
        added.append(key)
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if added:
        print("Added to .env:", ", ".join(added))
    else:
        print(".env already has everything.")
    print("\nIMPORTANT: copy .env to a USB stick or password manager now. The database cannot be read without FIELD_ENCRYPTION_KEY.")
    if "IPROG_API_TOKEN" in added:
        print("Next: open .env in Notepad, paste your iProg SMS token, and set SMS_ENABLED=True.")


if __name__ == "__main__":
    sys.exit(main())
