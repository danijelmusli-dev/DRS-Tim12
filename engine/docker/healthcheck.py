"""Docker healthcheck of the engine container: exit 0 only if GET /api/health answers 200 (database and Redis ok)."""

import sys
import urllib.error
import urllib.request

HEALTH_URL = "http://127.0.0.1:5000/api/health"
TIMEOUT_S = 4

try:
    with urllib.request.urlopen(HEALTH_URL, timeout=TIMEOUT_S) as response:
        sys.exit(0 if response.status == 200 else 1)
except (urllib.error.URLError, OSError):
    sys.exit(1)
