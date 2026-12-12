"""Settings for the school application. No external services in demo mode."""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
ENVIRONMENT = os.getenv("DJANGO_ENV", "local")
if ENVIRONMENT not in {"local", "demo", "production"}:
    raise ImproperlyConfigured("DJANGO_ENV harus local, demo, atau production.")
PRODUCTION = ENVIRONMENT == "production"
DEMO = ENVIRONMENT == "demo"
PREVIEW = DEMO and os.getenv("ARENA_PREVIEW") == "1"
DEBUG = not PRODUCTION and not PREVIEW and os.getenv("DJANGO_DEBUG") == "1"
LOCAL_DIR = BASE_DIR / "var"
if not PRODUCTION:
    LOCAL_DIR.mkdir(exist_ok=True, mode=0o700)


def signing_key():
    secret = os.getenv("DJANGO_SECRET_KEY")
    if PRODUCTION and (not secret or len(secret) < 50):
        raise ImproperlyConfigured("DJANGO_SECRET_KEY acak minimal 50 karakter diperlukan.")
    if secret:
        return secret
    path = LOCAL_DIR / f"{ENVIRONMENT}.key"
    if not path.exists():
        with path.open("x") as fp:
            path.chmod(0o600)
            fp.write(get_random_secret_key())
    return path.read_text().strip()


SECRET_KEY = signing_key()
ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]
if PREVIEW:
    ALLOWED_HOSTS.append(".e2b.app")
    # The proxy may forward an internal Host while the browser posts from the public HTTPS URL.
    # Trust only this preview's origin, not every application on the hosting domain.
    sandbox_id = os.getenv("E2B_SANDBOX_ID")
    if sandbox_id:
        preview_port = int(os.getenv("PORT", "8000"))
        CSRF_TRUSTED_ORIGINS = [f"https://{preview_port}-{sandbox_id}.e2b.app"]
if PRODUCTION and (
    not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS or not os.getenv("DJANGO_ALLOWED_HOSTS")
):
    raise ImproperlyConfigured("Tentukan DJANGO_ALLOWED_HOSTS untuk domain produksi.")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "academy",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.middleware.PageHeaders",
    "accounts.preview.PreviewSessions"
    if PREVIEW
    else "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
if not PREVIEW:
    MIDDLEWARE.append("django.middleware.clickjacking.XFrameOptionsMiddleware")
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "builtins": ["academy.templatetags.ui"],
            "context_processors": [
                "academy.context.school",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"

url = "" if DEMO else os.getenv("DATABASE_URL", "")
if PRODUCTION and not url.startswith(("postgres://", "postgresql://")):
    raise ImproperlyConfigured("DATABASE_URL PostgreSQL wajib untuk produksi.")
if url:
    DATABASES = {"default": dj_database_url.parse(url, conn_max_age=60, conn_health_checks=True)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": LOCAL_DIR / f"{ENVIRONMENT}.sqlite3",
            "OPTIONS": {"timeout": 10, "transaction_mode": "IMMEDIATE"},
        }
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# One partitioned, HttpOnly cookie for the embedded demo. The CSRF secret stays server-side.
CSRF_USE_SESSIONS = PREVIEW
if PREVIEW:
    MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
SESSION_COOKIE_NAME = "__Host-siakad_preview" if PREVIEW else f"siakad_{ENVIRONMENT}"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = PRODUCTION or PREVIEW
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "None" if PREVIEW else "Lax"
if PREVIEW or os.getenv("TRUST_PROXY_SSL") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = PRODUCTION
SECURE_HSTS_SECONDS = 31536000 if PRODUCTION else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = PRODUCTION
SECURE_HSTS_PRELOAD = PRODUCTION
SECURE_REFERRER_POLICY = "same-origin"
LANGUAGE_CODE = "id"
TIME_ZONE = "Asia/Kuching"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
WHITENOISE_AUTOREFRESH = WHITENOISE_USE_FINDERS = not PRODUCTION
if PRODUCTION:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["accounts.auth.SchoolBackend"]
CSRF_FAILURE_VIEW = "config.errors.csrf"
