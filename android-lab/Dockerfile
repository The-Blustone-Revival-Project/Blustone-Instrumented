FROM budtmo/docker-android:emulator_11.0@sha256:ee03fa21a88ea86fe5be803936391d82ee1a853cb19ac6a6e0800ebfcaaf6dc2
USER root
RUN apt-get update && apt-get install -y --no-install-recommends mesa-utils libegl1 pulseaudio pulseaudio-utils python3-pil \
    && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /opt/lab /lab-data && chown 1300:1301 /lab-data && wget -q -O /opt/lab/scrcpy-server \
    https://github.com/Genymobile/scrcpy/releases/download/v5.0.1/scrcpy-server-v5.0.1 \
    && echo '764eb6f79811d5211fe9df341120882ba9994c7a61b897d7bf3fb662e53bc536  /opt/lab/scrcpy-server' | sha256sum -c -
USER 1300:1301
