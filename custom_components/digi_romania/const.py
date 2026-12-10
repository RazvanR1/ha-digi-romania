"""Constants for the Digi România integration."""
from __future__ import annotations

from datetime import timedelta

DOMAIN = "digi_romania"

BASE_URL = "https://www.digi.ro"
LOGIN_PATH = "/auth/login"

CONF_COOKIES = "cookies"
CONF_SCAN_INTERVAL_HOURS = "scan_interval_hours"
DEFAULT_SCAN_INTERVAL_HOURS = 6
MIN_SCAN_INTERVAL_HOURS = 1
MAX_SCAN_INTERVAL_HOURS = 48

DEFAULT_SCAN_INTERVAL = timedelta(hours=DEFAULT_SCAN_INTERVAL_HOURS)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
