# Multi-arch OCI manifest digest supporting amd64, arm64/v8, arm/v7, and i386
FROM python:3.12.16-alpine3.25@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apk add --no-cache ca-certificates \
    && adduser -D -H -u 1000 -G dialout appuser

COPY requirements.txt /app/
RUN pip install --no-cache-dir --require-hashes -r /app/requirements.txt \
    && chown root:root /app/requirements.txt \
    && chmod 444 /app/requirements.txt

COPY panda_mqtt.py i18n.py /app/
RUN chown root:root /app/panda_mqtt.py /app/i18n.py \
    && chmod 444 /app/panda_mqtt.py /app/i18n.py

# Starts briefly as root only to read HA Supervisor's root-owned /data/options.json,
# load optional /ssl CA certificates, and detect host serial device GID, then permanently
# drops privileges to 'appuser' before opening network/MQTT connections or parsing RS485 data.
CMD ["python3", "-u", "/app/panda_mqtt.py"]
