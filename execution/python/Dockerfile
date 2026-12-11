FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN pip install --no-cache-dir \
    pymodbus==3.16.3 \
    pyserial==3.5 \
    pytest==8.3.5 \
    httpx==0.28.1 \
    paho-mqtt==2.2.0 \
    fastapi==0.115.6 \
    pydantic==2.10.4

RUN groupadd -g 10001 sandbox && \
    useradd -u 10001 -g 10001 -m -d /workspace -s /bin/bash sandbox && \
    mkdir -p /workspace && chown -R sandbox:sandbox /workspace

USER sandbox
WORKDIR /workspace
CMD ["sleep", "infinity"]
