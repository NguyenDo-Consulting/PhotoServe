#!/bin/sh

mosquitto -c /etc/mosquitto/mosquitto.conf -d

# Wait (up to ~15s) for Mosquitto to accept connections before starting the app.
tries=0
until python -c 'import socket; socket.create_connection(("127.0.0.1", 1886), 1)' 2>/dev/null; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ]; then
        echo "[START] Mosquitto did not come up on port 1886, exiting" >&2
        exit 1
    fi
    sleep 0.5
done

exec python -u /app/app.py
