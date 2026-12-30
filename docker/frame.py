"""Talks to the ePaper frame: MQTT messages, image rotation and serving the .bin over HTTP."""
import hashlib
import json
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import NamedTuple

import paho.mqtt.client as mqtt

import config
import likes
import nas
import photos
import places
import settings
import storage

TOPIC_SUB = f"/device/report/{config.DEVICE_ID}"
TOPIC_PUB = f"/inkjoyap/{config.DEVICE_ID}"

RETRY_SEC = 60  # How soon to try again when no photo could be prepared
STATE_FILE = Path(config.DATA_DIR) / "frame.json"  # Remembers the current and next photo across restarts


class Photo(NamedTuple):
    id: str
    path: str  # Where the original is on the NAS
    raw: bytes  # .bin data
    location: tuple[float, float] | None = None  # Latitude and longitude, if the photo has them


# Shared between the MQTT, dashboard and photo threads. Hold _lock when using these.
_lock = threading.Lock()
_current: Photo | None = None  # Last photo sent to the frame
_next: Photo | None = None  # Ready to be sent
_preparing = True  # A new "next" photo is being picked
_show_next = False  # Send the next photo at the next check-in, whatever the schedule says
_next_error = ""
_last_push_time = 0.0  # When the current photo was first sent
_sent_hash = ""  # Of the .bin data the frame was last sent
_resend = False  # The current photo converts differently since the restart, so send it again
_status = {
    "device_id": config.DEVICE_ID,
    "battery": None,
    "wifi_rssi": None,
    "last_heartbeat": "Never",
    "last_image_change": "Never",
}

_prepare_event = threading.Event()


def get_status() -> dict:
    with _lock:
        status = {
            **_status,
            "image_id": _current.id if _current else "",
            "original_path": _current.path if _current else "",
            "location": _current.location if _current else None,
            "next_id": _next.id if _next else "",
            "next_path": _next.path if _next else "",
            "preparing": _preparing,
            "show_next": _show_next,
            "next_error": _next_error,
        }
    status["place"] = places.nearest(status["location"])
    status["image_liked"] = likes.is_liked(status["original_path"])
    status["next_liked"] = likes.is_liked(status["next_path"])
    status["sleeping_until"] = settings.sleeping_until()
    return status


def get_photo(photo_id: str = "") -> Photo | None:
    """The current or next photo by id, or the current one if no id is given."""
    with _lock:
        if not photo_id:
            return _current
        return next((p for p in (_current, _next) if p and p.id == photo_id), None)


def _time_str(when: datetime) -> str:
    return when.strftime("%Y-%m-%d %I:%M:%S %p %Z").strip()


def _now_str() -> str:
    return _time_str(settings.local_now())


# ---- Remembering the photos across restarts ----

def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _save_state():
    """Call with _lock held."""
    try:
        storage.write_json(STATE_FILE, {
            "current": _current.path if _current else "",
            "next": _next.path if _next else "",
            "changed": _last_push_time,
            "sent": _sent_hash,
        })
    except OSError as e:
        print(f"[WARN] Could not save {STATE_FILE}, so a restart will change the picture: {e}")


def _load_state() -> dict | None:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError("expected an object")
        clean = {name: state.get(name, "") for name in ("current", "next", "sent")}
        if not all(isinstance(value, str) for value in clean.values()):
            raise ValueError("current, next and sent must be text")
        # Without a time, count from now. A time in the future would stop the picture from changing.
        return {**clean, "changed": min(float(state.get("changed", time.time())), time.time())}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as e:
        print(f"[WARN] Could not read {STATE_FILE}, starting with a new photo: {e}")
        return None


def _restore() -> bool:
    """Convert the photos from before the restart again. True if the next photo is ready too."""
    global _current, _next, _preparing, _next_error, _last_push_time, _sent_hash, _resend
    state = _load_state()
    if not state or not state["current"]:
        return False
    while True:
        _prepare_event.clear()
        with _lock:
            _preparing = True
        source = nas.get()
        try:
            converted = photos.convert_again([p for p in (state["current"], state["next"]) if p])
            break
        except Exception as e:
            print(f"[ERR] Could not reload the photos from before the restart: {e}")
        with _lock:
            _preparing = False
            _next_error = _error_text(source)
        _prepare_event.wait(RETRY_SEC)

    current, following = converted.get(state["current"]), converted.get(state["next"])
    if nas.get() != source or not state["next"].startswith(tuple(f"{f.rstrip('/')}/" for f in source.folders)):
        following = None  # The folders have changed since it was picked
    with _lock:
        _last_push_time = state["changed"]
        _sent_hash = state["sent"]
        _next_error = ""
        if current:
            _current = Photo(uuid.uuid4().hex[:14], *current)
            _resend = _hash(_current.raw) != _sent_hash
            _status["last_image_change"] = _time_str(
                datetime.fromtimestamp(_last_push_time, settings.local_now().tzinfo))
            print(f"[IMG] Remembered the current photo: {_current.path}"
                  + (" (converted differently, will send it again)" if _resend else ""))
        if following:
            _next = Photo(uuid.uuid4().hex[:14], *following)
            _preparing = False
    return following is not None


# ---- Choosing the next photo ----

def pick_another():
    """Replace the next photo with a different random one, in the background."""
    global _preparing, _show_next
    with _lock:
        if _preparing:
            return  # Already getting one
        _show_next = False  # Don't send a photo nobody has seen yet
        _preparing = True
    _prepare_event.set()


def set_show_next(photo_id: str) -> bool:
    """Send this photo at the next check-in. False if it is no longer the next photo."""
    global _show_next
    with _lock:
        if _preparing or not _next or _next.id != photo_id:
            return False
        _show_next = True
        return True


def cancel_show_next():
    global _show_next
    with _lock:
        _show_next = False


def _error_text(source: nas.NasSettings) -> str:
    if source == nas.NOT_SET_UP:
        return "The NAS isn't set up yet. Go to Settings, then NAS."
    return "Couldn't get a photo from the NAS"


def _prepare_next():
    global _next, _preparing, _next_error
    with _lock:
        _preparing = True
    try:
        while True:
            source = nas.get()
            picked = photos.pick_random_photo()
            if nas.get() == source:
                break  # Otherwise the NAS settings changed meanwhile, so pick again
    except Exception as e:
        print(f"[ERR] Could not prepare the next photo: {e}")
        picked = None
    with _lock:
        _preparing = False
        if picked:
            _next = Photo(uuid.uuid4().hex[:14], *picked)
            _next_error = ""
            _save_state()
        else:
            _next_error = _error_text(source)


def _photo_loop():
    if _restore():
        _prepare_event.wait()
    while True:
        _prepare_event.clear()
        _prepare_next()
        with _lock:
            ready = _next is not None
        # Wait to be asked for another, or retry on our own if there is nothing to show.
        _prepare_event.wait(None if ready else RETRY_SEC)


def start_photo_worker():
    threading.Thread(target=_photo_loop, daemon=True).start()


# ---- Talking to the frame ----

def _push_if_due(client: mqtt.Client):
    """Called whenever the frame checks in (login or heartbeat)."""
    global _current, _next, _preparing, _show_next, _last_push_time, _sent_hash, _resend
    awake = not settings.sleeping_until()
    with _lock:
        if _preparing:
            return
        due = awake and time.time() - _last_push_time >= config.ROTATE_INTERVAL_SEC
        changing = bool(_next) and (due or _show_next)
        if changing:
            _current = _next
            _next = None
            _preparing = True
            _show_next = False
            _last_push_time = time.time()
            _status["last_image_change"] = _now_str()
        elif not (_resend and awake):
            return
        photo = _current
        _resend = False
        _sent_hash = _hash(photo.raw)
        _save_state()

    _publish(client, "play", {
        "host": config.LOCAL_IP,
        "port": config.HTTP_PORT,
        "imgs": [{"imgid": photo.id, "imgurl": f"/img/{photo.id}.bin"}],
    }, photo.id)
    print(f"[MQTT] Sent PLAY command for {photo.path} -> http://{config.LOCAL_IP}:{config.HTTP_PORT}/img/{photo.id}.bin")
    if changing:
        _prepare_event.set()


def _publish(client: mqtt.Client, action: str, data: dict, msgid: str):
    msg = {"action": action, "data": data, "msgid": msgid, "stamac": config.DEVICE_ID}
    client.publish(TOPIC_PUB, json.dumps(msg), qos=1)


def _on_connect(client, userdata, flags, reason_code, properties=None):
    print(f"[MQTT] Connected to local broker on port {config.MQTT_PORT}")
    client.subscribe(TOPIC_SUB, qos=1)


def _on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except Exception:
        return
    if not isinstance(payload, dict):
        return

    action = payload.get("action")
    msgid = str(payload.get("msgid", ""))

    if action == "login":
        _publish(client, "login_ack", {"ack_msgid": msgid}, msgid)
        print(f"[MQTT] Acked login (msgid={msgid})")
        _push_if_due(client)

    elif action == "heart":
        _publish(client, "heart_ack", {"ack_msgid": msgid}, msgid)
        data = payload.get("data")
        if not isinstance(data, dict):
            data = {}
        with _lock:
            _status["battery"] = data.get("battery")
            _status["wifi_rssi"] = data.get("wifi_rssi")
            _status["last_heartbeat"] = _now_str()
        _push_if_due(client)


class ImageHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        photo = get_photo()
        if not self.path.startswith("/img/") or photo is None:
            self.send_response(404)
            self.end_headers()
            return
        payload = photo.raw
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        print(f"[HTTP] Served {len(payload)} bytes to {self.client_address[0]} ({self.path})")

    def log_message(self, format, *args):
        pass


def start_image_server():
    server = HTTPServer(("0.0.0.0", config.HTTP_PORT), ImageHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[HTTP] Image server listening on http://{config.LOCAL_IP}:{config.HTTP_PORT}")


def run_mqtt():
    """Connect to the broker and handle messages. Blocks forever."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="photoserve_local")
    client.on_connect = _on_connect
    client.on_message = _on_message
    client.connect("127.0.0.1", config.MQTT_PORT, 60)
    client.loop_forever()
