import os
from pathlib import Path

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env.local")
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is missing. Copy .env.example to .env and set a secret key."
    )

DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() in {"1", "true", "yes"}
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31_536_000
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
else:
    SECURE_SSL_REDIRECT = False

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "tracker.apps.TrackerConfig",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "tracker.context_processors.google_oauth",
                "tracker.context_processors.coordinator_counts",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

IS_VERCEL = os.getenv("VERCEL") == "1"
IS_RENDER = os.getenv("RENDER", "").lower() == "true"
IS_HOSTED_PRODUCTION = (IS_VERCEL or IS_RENDER) and not DEBUG
DB_ENGINE = os.getenv("DB_ENGINE", "postgresql").lower()
if IS_HOSTED_PRODUCTION:
    if DB_ENGINE != "postgresql":
        raise ImproperlyConfigured(
            "Hosted production requires DB_ENGINE=postgresql. "
            "Use an external PostgreSQL database such as Supabase."
        )
    _missing_database_settings = [
        name
        for name in ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST")
        if not os.getenv(name)
    ]
    if _missing_database_settings:
        raise ImproperlyConfigured(
            "Hosted production is missing database environment variables: "
            + ", ".join(_missing_database_settings)
        )

if DB_ENGINE == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("DB_NAME", "internship_tracker"),
            "USER": os.getenv("DB_USER", "postgres"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "PORT": os.getenv("DB_PORT", "5432"),
            # Supabase poolers can invalidate connections between requests.
            # A new checked connection per request avoids reusing stale sockets.
            "CONN_MAX_AGE": 0,
            # Revalidate persistent connections before using them; poolers can
            # close an idle connection between requests.
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "15")),
                "sslmode": os.getenv("DB_SSLMODE", "prefer"),
            },
        }
    }
elif DB_ENGINE == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    raise ImproperlyConfigured(
        "DB_ENGINE must be either 'postgresql' or 'sqlite'."
    )

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Kigali"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_ROOT = BASE_DIR / "media"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

SITE_ID = 1
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
GOOGLE_OAUTH_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "")
GOOGLE_OAUTH_ENABLED = bool(GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET)
SOCIALACCOUNT_ADAPTER = "tracker.adapters.GoogleStudentSocialAccountAdapter"
SOCIALACCOUNT_FORMS = {
    "signup": "tracker.forms.GoogleStudentSignupForm",
}
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": GOOGLE_OAUTH_CLIENT_ID,
            "secret": GOOGLE_OAUTH_CLIENT_SECRET,
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"prompt": "select_account"},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Deployment hardening (Vercel/Render + Supabase)
# ---------------------------------------------------------------------------

# Vercel and Render expose deployment host names through environment variables.
for _vercel_host in (
    os.getenv("VERCEL_URL"),
    os.getenv("VERCEL_BRANCH_URL"),
    os.getenv("VERCEL_PROJECT_PRODUCTION_URL"),
):
    if _vercel_host and _vercel_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_vercel_host)
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)

# Add the Vercel origin and API domain with
# DJANGO_CSRF_TRUSTED_ORIGINS=https://app.example.com,https://api.example.com.
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
_production_frontend_origin = (
    "https://internship-placement-tracker-le1d.vercel.app"
)
if _production_frontend_origin not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(_production_frontend_origin)
CSRF_TRUSTED_ORIGINS += [
    f"https://{host}" for host in ALLOWED_HOSTS if host.endswith(".vercel.app")
]
CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if DEBUG and not CORS_ALLOWED_ORIGINS:
    CORS_ALLOWED_ORIGINS = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
CSRF_TRUSTED_ORIGINS += CORS_ALLOWED_ORIGINS
CORS_ALLOW_CREDENTIALS = True
SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
CSRF_COOKIE_SAMESITE = os.getenv("CSRF_COOKIE_SAMESITE", SESSION_COOKIE_SAMESITE)
SESSION_COOKIE_DOMAIN = os.getenv("SESSION_COOKIE_DOMAIN") or None
CSRF_COOKIE_DOMAIN = os.getenv("CSRF_COOKIE_DOMAIN") or SESSION_COOKIE_DOMAIN

if not DEBUG:
    # Render/Vercel terminate HTTPS and forward the original scheme.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Static files: WhiteNoise serves CSS/JS straight from Django. It is added only
# when the package is installed, so older environments keep working.
STATIC_ROOT = BASE_DIR / "staticfiles"
try:
    import whitenoise  # noqa: F401
except ImportError:
    pass
else:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    # Serve from static/ directly so Vercel needs no collectstatic build step.
    WHITENOISE_USE_FINDERS = True

# Uploads (school-change evidence, documents). Hosted filesystems are
# temporary, so uploads must live in object storage in production.
MEDIA_URL = "media/"
SUPABASE_S3_BUCKET = os.getenv("SUPABASE_S3_BUCKET", "")
if IS_HOSTED_PRODUCTION and not SUPABASE_S3_BUCKET:
    raise ImproperlyConfigured(
        "Hosted production requires SUPABASE_S3_BUCKET and the Supabase S3 "
        "credentials so uploaded documents persist between requests."
    )
if SUPABASE_S3_BUCKET:
    _missing = [
        name
        for name in (
            "SUPABASE_S3_ENDPOINT",
            "SUPABASE_S3_ACCESS_KEY",
            "SUPABASE_S3_SECRET_KEY",
            "SUPABASE_S3_REGION",
        )
        if not os.getenv(name)
    ]
    if _missing:
        raise ImproperlyConfigured(
            "SUPABASE_S3_BUCKET is set but these variables are missing: "
            + ", ".join(_missing)
        )
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": SUPABASE_S3_BUCKET,
                "endpoint_url": os.environ["SUPABASE_S3_ENDPOINT"],
                "access_key": os.environ["SUPABASE_S3_ACCESS_KEY"],
                "secret_key": os.environ["SUPABASE_S3_SECRET_KEY"],
                "region_name": os.environ["SUPABASE_S3_REGION"],
                "addressing_style": "path",
                "default_acl": None,
                "querystring_auth": True,
                "file_overwrite": False,
            },
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }

# Email (password reset, notifications). Prints to the terminal while
# developing; set EMAIL_HOST and friends for real delivery.
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() in {"1", "true", "yes"}
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@internship-tracker.local")

# Send errors to the console so they show up in Vercel's runtime logs.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("DJANGO_LOG_LEVEL", "INFO")},
}
