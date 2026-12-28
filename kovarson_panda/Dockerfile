# Multi-arch OCI manifest digest supporting amd64, arm64/v8, arm/v7, and i386
FROM python:3.12.16-alpine3.25@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apk add --no-cache ca-certificates tzdata \
    && adduser -D -H -u 1000 -G dialout appuser

COPY requirements.txt /app/
RUN pip install --no-cache-dir --require-hashes -r /app/requirements.txt \
    && chown root:root /app/requirements.txt \
    && chmod 444 /app/requirements.txt

COPY panda_mqtt.py i18n.py alarms.py boiler_logic.py protocol.py state_machine.py web_ui.py card_installer.py kovarson-panda-card.js /app/
RUN chown root:root /app/panda_mqtt.py /app/i18n.py /app/alarms.py /app/boiler_logic.py /app/protocol.py /app/state_machine.py /app/web_ui.py /app/card_installer.py /app/kovarson-panda-card.js \
    && chmod 444 /app/panda_mqtt.py /app/i18n.py /app/alarms.py /app/boiler_logic.py /app/protocol.py /app/state_machine.py /app/web_ui.py /app/card_installer.py /app/kovarson-panda-card.js

# Starts briefly as root only to read HA Supervisor's root-owned /data/options.json,
# optionally install kovarson-panda-card.js into /homeassistant/www/kovarson_panda/,
# load optional /ssl CA certificates, and detect host serial device GID, then permanently
# drops privileges to 'appuser' before opening network/MQTT connections or parsing RS485 data.
CMD ["python3", "-u", "/app/panda_mqtt.py"]
