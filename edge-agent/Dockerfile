FROM python:3.13-slim

WORKDIR /opt/forgeot-edge
COPY pyproject.toml .
COPY core/ ./core/
COPY adapters/ ./adapters/
COPY security/ ./security/
COPY storage/ ./storage/

RUN pip install --no-cache-dir . && \
    useradd -m -u 10002 edge && \
    mkdir -p /var/lib/forgeot-edge && chown -R edge:edge /var/lib/forgeot-edge

USER edge
ENV PYTHONPATH=/opt/forgeot-edge
CMD ["python3", "-m", "core.agent"]
