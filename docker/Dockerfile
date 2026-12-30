# Builds the dashboard pages. Only the result is copied into the image below.
FROM node:24-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY public /src/public
COPY frontend ./
RUN npm run build

FROM python:3.12-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends mosquitto openssl && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir paho-mqtt pillow numpy pysmb smbprotocol opencv-python-headless

WORKDIR /app
COPY mosquitto.conf /etc/mosquitto/mosquitto.conf
# The .onnx file is the face detector, YuNet from github.com/opencv/opencv_zoo
COPY *.py *.onnx places.tsv.gz /app/
COPY --from=frontend /src/frontend/dist /app/public
COPY start.sh make-cert.sh /app/
# Strip Windows line endings, which would break the scripts
RUN sed -i 's/\r$//' /app/start.sh /app/make-cert.sh

EXPOSE 1886 8091 8092 8443
CMD ["sh", "/app/start.sh"]
