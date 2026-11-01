# config.py - Centralized configuration from .env and environment variables.
#
# Keep variable settings such as keys, database access, ports, and event times in the root .env.
# This module loads them for backend/core.py, run.py, Testconnection.py, and other consumers.
import ipaddress
import os
from datetime import datetime
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(BASE_DIR, '.env')

# override=True ensures .env wins over unrelated system variables such as a global DEBUG=release.
# This makes changes effective after restart. Omit .env from container/CI images when undesired.
load_dotenv(ENV_FILE, override=True)


def get_env(name, default=None):
    """Read an environment variable, treating an empty value as unset."""
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip()
    return value if value else default


def get_bool(name, default=False):
    """Read a boolean environment variable; accept 1, true, yes, or on."""
    value = get_env(name)
    if value is None:
        return default
    return value.lower() in ('1', 'true', 'yes', 'on')


# ============= Flask service =============
SECRET_KEY = get_env('SECRET_KEY', 'please enter key')

# Listen on 0.0.0.0 for LAN access; port 80 usually needs administrator rights on Windows.
HOST = get_env('HOST', '0.0.0.0')
PORT = int(get_env('PORT', '80'))

# Keep debug mode off by default; enable it explicitly for local development only.
DEBUG = get_bool('DEBUG', False)


# ============= MySQL =============
# Option 1: provide a full connection string; it overrides the SQL_* fields below.
DATABASE_URL = get_env('DATABASE_URL')

if not DATABASE_URL:
    # Option 2: configure fields separately for easier credential maintenance.
    SQL_USER = get_env('SQL_USER', 'root')
    SQL_PASSWORD = get_env('SQL_PASSWORD', '')
    SQL_HOST = get_env('SQL_HOST', 'localhost')
    SQL_PORT = get_env('SQL_PORT', '3306')
    SQL_DATABASE = get_env('SQL_DATABASE', 'olympics2026')
    SQL_CHARSET = get_env('SQL_CHARSET', 'utf8mb4')

    DATABASE_URL = (
        f"mysql+pymysql://{quote_plus(SQL_USER)}:{quote_plus(SQL_PASSWORD)}"
        f"@{SQL_HOST}:{SQL_PORT}/{SQL_DATABASE}?charset={SQL_CHARSET}"
    )
    # Redacted connection string for logs and diagnostics.
    DATABASE_URL_MASKED = (
        f"mysql+pymysql://{SQL_USER}:***@{SQL_HOST}:{SQL_PORT}/{SQL_DATABASE}"
        f"?charset={SQL_CHARSET}"
    )
else:
    SQL_USER = SQL_HOST = SQL_DATABASE = None


def mask_database_url(url):
    """Redact the password from a database URL."""
    if not url or '@' not in url:
        return url
    scheme, rest = url.split('://', 1) if '://' in url else ('', url)
    credentials, host_part = rest.rsplit('@', 1)
    user = credentials.split(':', 1)[0]
    prefix = f"{scheme}://" if scheme else ''
    return f"{prefix}{user}:***@{host_part}"


DATABASE_URL_SAFE = DATABASE_URL_MASKED if not get_env('DATABASE_URL') else mask_database_url(DATABASE_URL)


# ============= Event schedule =============
# Six schedule dates used to determine each event's day.
EVENT_DATES = {
    'day1': get_env('EVENT_DAY1', '2026-11-09'),
    'day2': get_env('EVENT_DAY2', '2026-11-10'),
    'day3': get_env('EVENT_DAY3', '2026-11-11'),
    'day4': get_env('EVENT_DAY4', '2026-11-12'),
    'day5': get_env('EVENT_DAY5', '2026-11-13'),
    'day6': get_env('EVENT_DAY6', '2026-11-14'),
}

# Final-day results unlock time (the management setting can override this default).
THIRD_DAY_RELEASE_TIME = get_env('THIRD_DAY_RELEASE_TIME', '2026-11-14 20:00:00')

try:
    RELEASE_TIME = datetime.strptime(THIRD_DAY_RELEASE_TIME, '%Y-%m-%d %H:%M:%S')
except ValueError:
    raise ValueError(
        f"Invalid THIRD_DAY_RELEASE_TIME format: {THIRD_DAY_RELEASE_TIME!r}; "
        "expected 'YYYY-MM-DD HH:MM:SS'"
    )


def _is_loopback_host(host):
    """Return whether the host is within IPv4 or IPv6 loopback space."""
    if not host:
        return False
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host.strip('[]')).is_loopback
    except ValueError:
        return False


def warn_if_unconfigured():
    """Warn clearly about missing settings that can break connections."""
    if not get_env('DATABASE_URL') and not get_env('SQL_PASSWORD'):
        print(
            "[config] Warning: SQL_PASSWORD and DATABASE_URL are unset; "
            f"using {DATABASE_URL_SAFE}"
        )
    if SECRET_KEY == 'please enter key':
        print("[config] Warning: SECRET_KEY is still the default; change it in .env before deployment")
    if DEBUG and not _is_loopback_host(HOST):
        print(
            "[config] Critical warning: DEBUG=true on a public HOST "
            f"(HOST={HOST}) exposes the Werkzeug interactive debugger and risks remote code execution. "
            "Set DEBUG=false for deployment, or enable it only with HOST=127.0.0.1."
        )
