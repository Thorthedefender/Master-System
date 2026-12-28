FROM python:3.13-slim@sha256:493c6c74ffc9a9c235ac232846b1fef2820e08dcdf3ac3218b31a9ca074ff66d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MSC_CONNECTOR_HOST=0.0.0.0 MSC_CONNECTOR_PORT=8443 \
    MSC_CONNECTOR_DB=/data/connector.sqlite3 \
    MSC_CONNECTOR_MASTER_URL=http://master-system:8000
WORKDIR /app
COPY services/connector/requirements.txt /tmp/requirements.txt
# Reviewed Linux/amd64 wheel hashes; unsupported artifact variants fail closed.
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/requirements.txt
COPY services/connector /app/services/connector
RUN mkdir -p /data && useradd --system --uid 11001 --home /nonexistent --shell /usr/sbin/nologin mscconnector \
    && chown -R mscconnector:mscconnector /data /app
USER 11001:11001
EXPOSE 8443
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8443/health',timeout=3).read()"
CMD ["python","-m","services.connector.msc_secure_connector_service"]
