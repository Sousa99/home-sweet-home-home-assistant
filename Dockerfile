FROM ghcr.io/home-assistant/home-assistant:2026.12.2

COPY config/ /config-seed/
COPY scripts/restore-state.sh /usr/local/bin/restore-state.sh
COPY scripts/fix-zha-serial.py /usr/local/bin/fix-zha-serial.py
COPY scripts/fix-http-proxy.py /usr/local/bin/fix-http-proxy.py
COPY scripts/ffmpeg-tcp.py /config-seed/scripts/ffmpeg-tcp.py
COPY scripts/camera-snapshot.py /config-seed/scripts/camera-snapshot.py
COPY scripts/camera-preset.py /config-seed/scripts/camera-preset.py

RUN chmod 0755 /usr/local/bin/restore-state.sh /usr/local/bin/fix-zha-serial.py \
    /usr/local/bin/fix-http-proxy.py /config-seed/scripts/ffmpeg-tcp.py \
    /config-seed/scripts/camera-snapshot.py /config-seed/scripts/camera-preset.py \
    && mkdir -p /config-seed/media/camera /config-seed/www/camera
