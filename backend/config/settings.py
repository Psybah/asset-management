"""Django settings for the Ledger asset management backend."""

import os
import sys
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

try:  # optional .env support
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # pragma: no cover
    pass


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


SECRET_KEY = os.environ.get(
    "SECRET_KEY", "django-insecure-dev-only-change-me-ledger-asset-management"
)
DEBUG = env_bool("DEBUG", True)
ALLOWED_HOSTS = [h for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "accounts",
    "assets",
    "survey",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves /static/ in production
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

def _database_url():
    """SQLite locally; DATABASE_URL in production. Prefer the direct Neon URL when both are set."""
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL") or ""
    if not url:
        return f"sqlite:///{BASE_DIR / 'db.sqlite3'}"
    # Neon appends channel_binding=require; it breaks PgBouncer and some PaaS libpq builds.
    # sslmode=require is enough.
    return (
        url.replace("channel_binding=require&", "")
        .replace("&channel_binding=require", "")
        .replace("?channel_binding=require", "?")
        .rstrip("?&")
    )


_TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if _TESTING:
    # Never create a test database on Neon / Render when DATABASE_URL is in the environment.
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
else:
    _db_url = _database_url()
    _pooled = "-pooler." in _db_url
    DATABASES = {
        "default": dj_database_url.parse(_db_url, conn_max_age=0 if _pooled else 600, conn_health_checks=True)
    }
    if _pooled:
        DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    if "neon.tech" in _db_url:
        DATABASES["default"].setdefault("OPTIONS", {})
        DATABASES["default"]["OPTIONS"].setdefault("sslmode", "require")

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Lagos"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Uploaded asset photos (served by Django itself only when DEBUG is on).
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
ASSET_IMAGE_MAX_BYTES = 5 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS — the Vite dev server by default; extra origins via CORS_ALLOWED_ORIGINS.
CORS_ALLOWED_ORIGINS = sorted(
    {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        FRONTEND_URL,
        *[o for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o],
    }
)

# Render: the web app's URL gets a random suffix (ledger-web-xxxx.onrender.com); accept it
# even if FRONTEND_URL was not set. Extra patterns via CORS_ALLOWED_ORIGIN_REGEXES.
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https://ledger-web[a-z0-9-]*\.onrender\.com$",
    *[r for r in os.environ.get("CORS_ALLOWED_ORIGIN_REGEXES", "").split(",") if r],
]

# Production behind a TLS-terminating proxy (Render, Railway, etc.).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "https://*.onrender.com").split(",") if o]
# Serve uploaded photos from Django itself (fine for a project-sized deployment).
SERVE_MEDIA = env_bool("SERVE_MEDIA", True)

# Development only: let phones on the same Wi-Fi reach the API (survey, QR scans).
if DEBUG:
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, "*"]
    CORS_ALLOWED_ORIGIN_REGEXES = [
        *CORS_ALLOWED_ORIGIN_REGEXES,
        r"^http://(192\.168|10)\.\d{1,3}\.\d{1,3}(\.\d{1,3})?:5173$",
        r"^http://172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}:5173$",
    ]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.MultiTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
        "accounts.permissions.IsManagerOrReadOnly",
    ],
    "DEFAULT_PAGINATION_CLASS": None,
    "COERCE_DECIMAL_TO_STRING": False,
    "DATE_FORMAT": "%Y-%m-%d",
    # Public survey submissions are rate-limited per client IP.
    "DEFAULT_THROTTLE_RATES": {"survey": os.environ.get("SURVEY_THROTTLE_RATE", "300/hour")},  # office Wi-Fi = one shared IP
}
