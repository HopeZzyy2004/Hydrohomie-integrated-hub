import os
from pathlib import Path
from django.contrib.messages import constants as message_constants
from dotenv import load_dotenv
from datetime import timedelta
import sys
from .dbconfig import build_databases

BASE_DIR = Path(__file__).resolve().parent.parent

# The installed app keeps data outside the program folder. By default it stays next to the code.
DATA_DIR = Path(os.getenv("HYDROHOMIE_DATA_DIR", BASE_DIR))
load_dotenv(DATA_DIR / ".env")

def env_list(name, default=""):
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing. Add it to the .env file (python scripts/make_env.py creates one).")
if "test" not in sys.argv and (len(SECRET_KEY) < 32 or SECRET_KEY.startswith(("put-a-long", "changeme", "paste"))):
    raise RuntimeError("SECRET_KEY is too short or still a placeholder. Use a random value of 32+ characters.")


def _field_encryption_key():
    """Key that encrypts residents' personal data in the database. Keep a copy somewhere safe, apart from
    the database and its backups: without it that data cannot be read again."""
    key = os.getenv("FIELD_ENCRYPTION_KEY", "").strip()
    if key:
        return key
    if "test" in sys.argv:
        import base64
        import hashlib
        return base64.urlsafe_b64encode(hashlib.sha256(SECRET_KEY.encode()).digest()).decode()
    from cryptography.fernet import Fernet
    from dotenv import set_key
    key = Fernet.generate_key().decode()
    env_file = DATA_DIR / ".env"
    env_file.touch(exist_ok=True)
    set_key(str(env_file), "FIELD_ENCRYPTION_KEY", key, quote_mode="always")
    print("\n*** Created FIELD_ENCRYPTION_KEY in " + str(env_file) + ". Back up that file somewhere safe: "
          "without this key, resident data in the database cannot be read. ***\n", flush=True)
    return key


FIELD_ENCRYPTION_KEY = _field_encryption_key()
FIELD_ENCRYPTION_OLD_KEYS = tuple(k.strip() for k in os.getenv("FIELD_ENCRYPTION_OLD_KEYS", "").split(",") if k.strip())

DEBUG = os.getenv("DEBUG", "False") == "True"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
TRUSTED_PROXY_IPS = env_list("TRUSTED_PROXY_IPS", "127.0.0.1,::1")



INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "axes",
    "monitor",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "monitor.middleware.NoIndexMiddleware",
    "monitor.middleware.SecurityHeadersMiddleware",
    "monitor.middleware.NoStoreMiddleware",
    "monitor.setup_middleware.FirstRunSetupMiddleware",
    "axes.middleware.AxesMiddleware",
    "monitor.audit.AuditMiddleware",
]

ROOT_URLCONF = "hydrohomie.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "monitor.roles.role_context",
            ],
        },
    },
]

WSGI_APPLICATION = "hydrohomie.wsgi.application"

DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").strip().lower()

DATABASES = build_databases(os.environ, DATA_DIR)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_CLIENT_IP_CALLABLE = "monitor.appapi._client_ip"
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "lockout.html"

SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

FIRST_RUN_SETUP = False

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

# ---------- SMS (Twilio) ----------
# Keys live in .env only. Never put them in code or commit them.
SMS_ENABLED = os.getenv("SMS_ENABLED", "False") == "True"
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
# Use ONE of these two. The messaging service wins if both are set.
TWILIO_FROM = os.getenv("TWILIO_FROM", "")
TWILIO_MESSAGING_SERVICE_SID = os.getenv("TWILIO_MESSAGING_SERVICE_SID", "")
# Which SMS service sends the messages: "twilio" or "semaphore" (a Philippine provider, semaphore.co).
SMS_PROVIDER = (os.getenv("SMS_PROVIDER", "twilio").strip().lower() or "twilio")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
IPROG_API_TOKEN = os.getenv("IPROG_API_TOKEN", "").strip()
SEMAPHORE_API_KEY = os.getenv("SEMAPHORE_API_KEY", "").strip()
SEMAPHORE_SENDER_NAME = os.getenv("SEMAPHORE_SENDER_NAME", "").strip()
# Priority messages skip Semaphore's queue (2 credits each). Worth it for flood alerts.
SEMAPHORE_PRIORITY = os.getenv("SEMAPHORE_PRIORITY", "False").strip().lower() == "true"
# Send in a background thread so a slow SMS never delays sensor readings.
SMS_ASYNC = True

PUBLIC_PUBLISH_ENABLED = os.getenv("PUBLIC_PUBLISH_ENABLED", "False").strip().lower() == "true"
PUBLIC_SITE_URL = os.getenv("PUBLIC_SITE_URL", "").strip()
PUBLIC_SITE_TOKEN = os.getenv("PUBLIC_SITE_TOKEN", "").strip()
PUBLIC_PUBLISH_INTERVAL = int(os.getenv("PUBLIC_PUBLISH_INTERVAL", "30"))

MESSAGE_TAGS = {message_constants.ERROR: "danger"}


if "test" in sys.argv:
    # Unit tests log in with Django's normal backend. Lockout has its own test.
    AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
    AXES_ENABLED = False
    
HTTPS_ONLY = os.environ.get("HYDROHOMIE_HTTPS", "0") == "1"
if HTTPS_ONLY:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

HTTPS_ONLY = os.environ.get("HYDROHOMIE_HTTPS", "0") == "1" and "test" not in sys.argv

