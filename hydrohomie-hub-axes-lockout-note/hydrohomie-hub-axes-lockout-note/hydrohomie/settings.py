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
    raise RuntimeError("SECRET_KEY is missing. Add it to the .env file.")

DEBUG = os.getenv("DEBUG", "False") == "True"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")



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
# The Control Center is only opened on the hub laptop itself, so every request comes from
# 127.0.0.1 and an address-based lockout would lock out everyone at once. The lockout is
# therefore per username. If the hub is ever opened from other devices, add "ip_address".
AXES_LOCKOUT_PARAMETERS = ["username"]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "lockout.html"
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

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

# ---------- SMS (IPROG SMS) ----------
# Keys live in .env only. Never put them in code or commit them.
SMS_ENABLED = os.getenv("SMS_ENABLED", "False") == "True"
IPROG_API_TOKEN = os.getenv("IPROG_API_TOKEN", "").strip()
# Optional. IPROG SMS accepts 0, 1 or 2. Blank = use their default.
_provider = os.getenv("IPROG_SMS_PROVIDER", "").strip()
IPROG_SMS_PROVIDER = int(_provider) if _provider in ("0", "1", "2") else None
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
    SILENCED_SYSTEM_CHECKS = SILENCED_SYSTEM_CHECKS + ["axes.W003"]
    
HTTPS_ONLY = os.environ.get("HYDROHOMIE_HTTPS", "0") == "1"
if HTTPS_ONLY:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

HTTPS_ONLY = os.environ.get("HYDROHOMIE_HTTPS", "0") == "1" and "test" not in sys.argv

