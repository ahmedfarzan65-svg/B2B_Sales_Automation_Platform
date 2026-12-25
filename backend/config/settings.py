import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

_env_file = ROOT_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        if "=" in _line and not _line.startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


def env(name, default=None):
    return os.environ.get(name, default)


TESTING = "pytest" in sys.modules or "test" in sys.argv[1:2]
DEBUG = env("DJANGO_DEBUG") == "1"
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ENCRYPTION_KEY = os.environ["ENCRYPTION_KEY"]
ALLOWED_HOSTS = env("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
PUBLIC_BASE_URL = env("PUBLIC_BASE_URL", "http://localhost:5173")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "shared",
] + [f"apps.{n}" for n in (
    "accounts", "tenancy", "audit", "icp", "companies", "contacts", "leads", "lists", "enrichment",
    "mailboxes", "campaigns", "sending", "inbox", "crm", "deliverability", "channels", "ai_gateway",
    "strategist", "analytics", "integrations", "billing", "compliance", "platform_admin",
)]

MIDDLEWARE = [
    "shared.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]


def _database(url):
    u = urlparse(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": u.path.lstrip("/"),
        "USER": unquote(u.username or ""),
        "PASSWORD": unquote(u.password or ""),
        "HOST": u.hostname,
        "PORT": str(u.port or 5432),
        "ATOMIC_REQUESTS": True,  # RLS context is transaction-local
        "CONN_HEALTH_CHECKS": True,
    }


def _pooled(database):
    """A bounded pool per process: a burst of requests waits for a connection instead of exhausting
    PostgreSQL. Persistent per-thread connections (CONN_MAX_AGE) leak under thread-per-request servers."""
    database["OPTIONS"] = {"pool": {"min_size": 1, "max_size": int(env("DB_POOL_MAX", 10)), "timeout": 20}}
    return database


# Migrations and tests run as the schema owner; the running app uses the restricted role.
_MIGRATING = TESTING or any(c in sys.argv for c in ("migrate", "makemigrations", "showmigrations"))
DATABASES = {"default": _database(os.environ["MIGRATION_DATABASE_URL" if _MIGRATING else "DATABASE_URL"])}
if not _MIGRATING:
    _pooled(DATABASES["default"])
# Separate suffixes let several test runs share one PostgreSQL server.
DATABASES["default"]["TEST"] = {"NAME": "test_pf_" + env("TEST_DB_SUFFIX", "main")}

REDIS_URL = env("REDIS_URL")
if REDIS_URL and not TESTING:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                          "OPTIONS": {"MAX_ENTRIES": 10000}}}

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULE = {
    "tick": {"task": "config.celery.tick", "schedule": 10.0},
    "housekeeping": {"task": "config.celery.housekeeping", "schedule": 3600.0},
}

AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
if TESTING:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG and not TESTING
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
SESSION_IDLE_TIMEOUT = int(env("SESSION_IDLE_TIMEOUT", 60 * 60 * 2))
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
if env("BEHIND_TLS") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 20000

USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
PRIVATE_STORAGE_DIR = BASE_DIR / "var"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.integrations.auth.ApiKeyAuthentication",
        "shared.auth.CookieSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["shared.renderers.EnvelopeRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser", "rest_framework.parsers.MultiPartParser"],
    "DEFAULT_PAGINATION_CLASS": "shared.pagination.Pagination",
    "EXCEPTION_HANDLER": "shared.api.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "PAGE_SIZE": 50,
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "ProspectFlow API",
    "VERSION": "1.0.0",
    "DESCRIPTION": "Multi-tenant B2B sales automation. Browser clients use session cookies + CSRF; "
                   "integrations use a workspace-scoped API key in the Authorization header.",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Live email is opt-in. Without it every message goes to the sandbox transport (NFR-PRIV-03).
EMAIL_LIVE_SENDING = env("EMAIL_LIVE_SENDING") == "1"
EMAIL_ALLOWLIST = [e.strip().lower() for e in env("EMAIL_ALLOWLIST", "").split(",") if e.strip()]
SYSTEM_EMAIL_FROM = env("SYSTEM_EMAIL_FROM", "no-reply@prospectflow.local")
SMTP_HOST = env("SMTP_HOST")
if SMTP_HOST:
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.smtp.EmailBackend", "OPTIONS": {
        "host": SMTP_HOST, "port": int(env("SMTP_PORT", 587)), "username": env("SMTP_USER", ""),
        "password": env("SMTP_PASSWORD", ""), "use_tls": True}}}
else:  # local development: system mail is written to logs/mail/
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.filebased.EmailBackend",
                           "OPTIONS": {"file_path": str(ROOT_DIR / "logs" / "mail")}}}

LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)


def _file_handler(name, level="INFO"):
    return {"class": "logging.handlers.RotatingFileHandler", "filename": str(LOG_DIR / name),
            "maxBytes": 5_000_000, "backupCount": 3, "formatter": "std", "level": level,
            "filters": ["context", "redact"], "delay": True, "encoding": "utf-8"}


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"context": {"()": "shared.logs.ContextFilter"}, "redact": {"()": "shared.logs.RedactFilter"}},
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "std", "filters": ["context", "redact"]},
        "app": _file_handler("app.log"),
        "errors": _file_handler("errors.log", "ERROR"),
        "security": _file_handler("security.log"),
        "worker": _file_handler("worker.log"),
    },
    "loggers": {
        "": {"handlers": ["console", "app", "errors"], "level": "WARNING" if TESTING else "INFO"},
        "security": {"handlers": ["security"], "level": "INFO"},
        "worker": {"handlers": ["worker"], "level": "INFO"},
    },
}

# Daily DNS blocklist lookups of sending domains; never from the test suite.
DNSBL_MONITORING = env("DNSBL_MONITORING", "1") == "1" and not TESTING

if env("SENTRY_DSN") and not TESTING:
    import sentry_sdk
    sentry_sdk.init(dsn=env("SENTRY_DSN"), send_default_pii=False)
