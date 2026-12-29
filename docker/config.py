"""Settings, read from environment variables (see docker-compose.yml)."""
import os


def _csv(name: str, default: str) -> list[str]:
    return [d.strip() for d in os.getenv(name, default).split(",") if d.strip()]


# Network
LOCAL_IP = os.getenv("LOCAL_IP", "192.168.1.22")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1886"))
HTTP_PORT = int(os.getenv("HTTP_PORT", "8091"))
WEB_PORT = int(os.getenv("WEB_PORT", "8092"))
HTTPS_PORT = int(os.getenv("HTTPS_PORT", "8443"))
TZ_NAME = os.getenv("TZ", "America/New_York")

# Where settings changed from the dashboard are saved (mounted from ./data in docker-compose.yml)
DATA_DIR = os.getenv("DATA_DIR", "/data")

# Frame
DEVICE_ID = os.getenv("DEVICE_ID", "").strip()
if not DEVICE_ID:
    raise SystemExit("DEVICE_ID is not set. Add it to .env (see .env.example).")
ROTATE_INTERVAL_SEC = int(os.getenv("ROTATE_INTERVAL_SEC", "21600"))
LIKE_WEIGHT = max(1.0, float(os.getenv("LIKE_WEIGHT", "50")))

# Files and folders to skip on the NAS. The rest of the NAS settings are on the dashboard (see nas.py).
EXCLUDE_DIRS = set(_csv("EXCLUDE_DIRS", "@eaDir,.DS_Store,Thumbs.db"))

# Image conversion
PORTRAIT_MODE = os.getenv("PORTRAIT_MODE", "false").lower() == "true"
GAMMA = float(os.getenv("GAMMA", "0.78"))
CONTRAST_BOOST = float(os.getenv("CONTRAST_BOOST", "1.05"))
COLOR_BOOST = float(os.getenv("COLOR_BOOST", "1.25"))
